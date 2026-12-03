"""Physically verify the explicit between-episode reset boundary once."""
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


def _write_json(path: Path, payload: Any) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _scenario(path: Path, scenario_id: str) -> tuple[tuple[float, float], ...]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = list(data["training_scenarios"]) + list(data["validation_scenarios"])
    found = [item for item in items if item["scenario_id"] == scenario_id]
    if len(found) != 1:
        raise RuntimeError(f"scenario {scenario_id} is not unique")
    return tuple(tuple(float(value) for value in xy) for xy in found[0]["spawns"])


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "repository-root", "world-usd", "textured-world-usd", "locobot-usd", "stretch-usd",
        "map-pgm", "map-yaml", "split-json", "asset-contract-json", "result-root",
    ):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--headless", action="store_true", required=True)
    parser.add_argument("--from-scenario", default="TR000")
    parser.add_argument("--to-scenario", default="TR001")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repo / "isaac_marl").resolve(strict=True)))
    if args.device != "cuda:0" or not args.headless:
        raise RuntimeError("reset smoke requires headless cuda:0")
    from isaac_marl.integrations.isaac3d_goal.asset_contract import (
        Isaac3DGoalConfig, load_asset_contract, require_output_outside_vendor,
    )
    source_paths = {
        key.replace("_", "-"): Path(value).resolve(strict=True)
        for key, value in vars(args).items()
        if key in {
            "world_usd", "textured_world_usd", "locobot_usd", "stretch_usd",
            "map_pgm", "map_yaml", "split_json", "asset_contract_json",
        }
    }
    result_root = Path(args.result_root).resolve(strict=False)
    environment_root = (repo / "environment").resolve(strict=True)
    require_output_outside_vendor(result_root, environment_root)
    if result_root.exists():
        raise RuntimeError(f"result root exists: {result_root}")
    source_spawns = _scenario(source_paths["split-json"], args.from_scenario)
    target_spawns = _scenario(source_paths["split-json"], args.to_scenario)
    config = Isaac3DGoalConfig(
        repository_root=repo,
        environment_root=environment_root,
        world_usd=source_paths["world-usd"],
        textured_world_usd=source_paths["textured-world-usd"],
        locobot_usd=source_paths["locobot-usd"],
        stretch_usd=source_paths["stretch-usd"],
        map_pgm=source_paths["map-pgm"],
        map_yaml=source_paths["map-yaml"],
        asset_contract_json=source_paths["asset-contract-json"],
        result_root=result_root,
        spawns_xy=source_spawns,
        headings_rad=(0.0,) * 4,
    )
    asset_contract, bindings = load_asset_contract(config.asset_contract_json)
    result_root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(config.asset_contract_json, result_root / "asset_contract.json")
    from isaaclab.app import AppLauncher
    app = AppLauncher(headless=True, device=args.device).app
    del app
    from isaac_marl.integrations.isaac3d_goal.goal_follower import NavigationStatus, WheelCommand
    from isaac_marl.integrations.isaac3d_goal.physics_session import Isaac3DPhysicsSession

    session = None
    error = None
    summary: dict[str, Any]
    try:
        session = Isaac3DPhysicsSession(config, bindings)
        session.setup()
        initial = session.state()
        for _ in range(30):
            commands = tuple(
                WheelCommand(
                    robot_index=index,
                    status=NavigationStatus.ACTIVE,
                    body_v_mps=0.1,
                    body_w_radps=0.0,
                    left_wheel_radps=2.0,
                    right_wheel_radps=2.0,
                    joint_ids=session.wheel_joint_ids[index],
                    goal_distance_m=1.0,
                )
                for index in range(4)
            )
            session.step_commands(commands)
        moved = session.state()
        pre_reset_displacement = np.linalg.norm(
            moved.root_position_xyz[:, :2] - initial.root_position_xyz[:, :2], axis=1
        )
        reset_state = session.reset_episode(
            spawns_xy=target_spawns,
            headings_rad=(0.0,) * 4,
            settle_steps=20,
        )
        sensors = session.read_sensors(frame_token=0)
        xy_error = np.linalg.norm(
            reset_state.root_position_xyz[:, :2] - np.asarray(target_spawns), axis=1
        )
        yaw_error = np.abs((reset_state.root_yaw_rad + math.pi) % (2.0 * math.pi) - math.pi)
        root_speed = np.linalg.norm(reset_state.root_linear_velocity_xyz, axis=1)
        wheel_speed = np.abs(reset_state.wheel_measured_radps)
        checks = {
            "moved_before_reset": bool(np.max(pre_reset_displacement) > 0.01),
            "exactly_one_explicit_reset": session.episode_reset_count == 1,
            "xy_error_le_0_05m": bool(np.max(xy_error) <= 0.05),
            "yaw_error_le_0_03rad": bool(np.max(yaw_error) <= 0.03),
            "root_speed_le_0_10mps": bool(np.max(root_speed) <= 0.10),
            "wheel_speed_le_0_20radps": bool(np.max(wheel_speed) <= 0.20),
            "wheel_targets_zero": bool(np.max(np.abs(session.last_wheel_targets)) == 0.0),
            "finite_state": all(np.isfinite(array).all() for array in (
                reset_state.root_position_xyz, reset_state.root_yaw_rad,
                reset_state.root_linear_velocity_xyz, reset_state.wheel_measured_radps,
            )),
            "lidar_beams_valid": tuple(sensors.beam_counts) == tuple(config.lidar_beams),
            "contact_finite": bool(np.isfinite(sensors.contact_force_norm).all()),
            "zero_optimizer_steps": True,
        }
        summary = {
            "schema_version": "terra024-episode-reset-smoke-v1",
            "status": "PASS" if all(checks.values()) else "PARTIAL",
            "task_id": "TERRA-024",
            "from_scenario": args.from_scenario,
            "to_scenario": args.to_scenario,
            "physics_steps": session.physics_steps,
            "pre_reset_displacement_m": pre_reset_displacement.tolist(),
            "reset_xy_error_m": xy_error.tolist(),
            "reset_yaw_error_rad": yaw_error.tolist(),
            "reset_root_speed_mps": root_speed.tolist(),
            "reset_wheel_speed_radps": wheel_speed.tolist(),
            "reset_count": session.episode_reset_count,
            "reset_finalization_count": session.episode_reset_finalization_count,
            "checks": checks,
            "runtime_counts": {"optimizer_steps": 0, "external_2d_vendor_environments": 0},
            "asset_contract_status": asset_contract["status"],
            "error": None,
        }
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        summary = {
            "schema_version": "terra024-episode-reset-smoke-v1",
            "status": "PARTIAL",
            "task_id": "TERRA-024",
            "physics_steps": 0 if session is None else session.physics_steps,
            "error": error,
            "traceback": traceback.format_exc(),
        }
    _write_json(result_root / "summary.json", summary)
    print(json.dumps({
        "status": summary["status"],
        "result_root": result_root.as_posix(),
        "physics_steps": summary.get("physics_steps", 0),
            "reset_count": summary.get("reset_count", 0),
            "reset_finalization_count": summary.get("reset_finalization_count", 0),
        "error": error,
    }, sort_keys=True, allow_nan=False), flush=True)
    sys.stdout.flush()
    os._exit(0 if summary["status"] == "PASS" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
