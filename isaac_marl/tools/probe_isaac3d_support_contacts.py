#!/usr/bin/env python3
"""Attribute robot support contacts on one procedural flat ground in a fresh Isaac process.

The module is import-safe without Isaac. ``run`` is the only subcommand that launches Isaac; it
creates a project-owned flat cuboid and four articulations from read-only vendor USDs. ``verify``,
``audit``, and ``plot`` consume only persisted result evidence. No production controller or root
pose is modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import traceback
from datetime import datetime, timezone
from typing import Any, Iterable


TRACE_SCHEMA = "terra-019a2c-support-contact-trace-v1"
METADATA_SCHEMA = "terra-019a2c-support-contact-metadata-v1"
SUMMARY_SCHEMA = "terra-019a2c-support-contact-summary-v1"
MANIFEST_SCHEMA = "terra-019a2c-support-contact-figure-manifest-v1"
AUDIT_SCHEMA = "terra-019a2c-support-contact-audit-v1"
PHYSICS_DT = 1.0 / 60.0
CONTROL_DECIMATION = 4
PHASES = (
    ("settle", 0.0, 30),
    ("low_speed_straight", 0.05, 45),
)
ROBOT_TYPES = ("locobot", "locobot", "locobot", "stretch")
SPAWNS_XY = ((-3.0, 0.0), (-1.0, 0.0), (1.0, 0.0), (3.0, 0.0))
WHEEL_RADII_M = (0.035, 0.035, 0.035, 0.050)
WHEEL_BASES_M = (0.230, 0.230, 0.230, 0.340)
GROUND_PATH = "/World/TERRA019A2C/Ground"
ROBOT_ROOT = "/World/TERRA019A2C/Robots"
DIAGNOSES = (
    "LOCOBOT_NONDRIVE_SUPPORT_GEOMETRY",
    "VENDOR_WORLD_CONTACT_CONTEXT_FAILURE",
    "LOCOBOT_DRIVE_COUPLING_FAILURE",
    "FLAT_GROUND_CONTACT_VIEW_FAILURE",
    "UNRESOLVED",
)


class SupportDiagnosticError(RuntimeError):
    """Raised when the diagnostic cannot satisfy its frozen evidence contract."""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    for name in (
        "repository_root",
        "locobot_usd",
        "stretch_usd",
        "asset_contract_json",
        "historical_audit_json",
        "result_root",
    ):
        run.add_argument("--" + name.replace("_", "-"), required=True)
    run.add_argument("--device", required=True)
    run.add_argument("--headless", action="store_true", required=True)
    run.add_argument(
        "--task-id",
        choices=(
            "TERRA-019A2C",
            "TERRA-019A4",
            "TERRA-019A5",
            "TERRA-019A6",
            "TERRA-019A8",
            "TERRA-019A9",
            "TERRA-019A10",
            "TERRA-019A11",
            "TERRA-019A12",
            "TERRA-019A13",
            "TERRA-019A14",
            "TERRA-019A15",
            "TERRA-019A16",
            "TERRA-019A17",
        ),
        default="TERRA-019A2C",
    )
    verify = sub.add_parser("verify")
    verify.add_argument("--result-root", required=True)
    audit = sub.add_parser("audit")
    audit.add_argument("--result-root", required=True)
    plot = sub.add_parser("plot")
    plot.add_argument("--result-root", required=True)
    return parser


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _jsonable(value: Any) -> Any:
    try:
        import numpy as np

        if isinstance(value, np.ndarray):
            return _jsonable(value.tolist())
        if isinstance(value, np.generic):
            return _jsonable(value.item())
    except ImportError:
        pass
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _write_json_exclusive(path: Path, value: Any) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(_jsonable(value), handle, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False)
        handle.write("\n")


def _strict_load(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(
            handle,
            parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)),
        )


def _read_trace(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.endswith("\n"):
                raise SupportDiagnosticError(f"trace line {line_number} lacks terminating newline")
            rows.append(
                json.loads(
                    line,
                    parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)),
                )
            )
    return rows


def _vendor_integrity(repository_root: Path) -> dict[str, Any]:
    snapshot = repository_root / "docs" / "vendor" / "environment_snapshot.sha256"
    records: list[tuple[str, str]] = []
    malformed: list[int] = []
    for line_number, line in enumerate(snapshot.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line)
        if match is None:
            malformed.append(line_number)
        else:
            records.append((match.group(2).replace("\\", "/"), match.group(1).lower()))
    expected = {path: digest for path, digest in records}
    current = {
        path.relative_to(repository_root).as_posix(): path
        for path in (repository_root / "environment").rglob("*")
        if path.is_file()
    }
    mismatches = [
        relative
        for relative, path in current.items()
        if relative in expected and _hash_file(path) != expected[relative]
    ]
    result = {
        "snapshot_sha256": _hash_file(snapshot),
        "snapshot_records": len(records),
        "vendor_files": len(current),
        "vendor_bytes": sum(path.stat().st_size for path in current.values()),
        "malformed": len(malformed),
        "duplicate": len(records) - len(expected),
        "missing": len(set(expected) - set(current)),
        "extra": len(set(current) - set(expected)),
        "mismatch": len(mismatches),
    }
    result["exact"] = (
        result["snapshot_records"] == 207
        and result["vendor_files"] == 207
        and result["vendor_bytes"] == 190884990
        and result["snapshot_sha256"]
        == "7707ed4264ff6bdc705c0d08d5247641139ed9f80a2f7fde889dca60194d4277"
        and not any(
            result[key] for key in ("malformed", "duplicate", "missing", "extra", "mismatch")
        )
    )
    return result


def _validate_result_root(result_root: Path, environment_root: Path) -> None:
    result = result_root.resolve(strict=False)
    environment = environment_root.resolve(strict=True)
    if result == environment or environment in result.parents:
        raise SupportDiagnosticError("result root resolves under immutable environment/**")
    if result.exists():
        raise SupportDiagnosticError(f"result root already exists: {result}")


def wheel_targets(body_v_mps: float, radius_m: float) -> tuple[float, float]:
    if radius_m <= 0.0:
        raise SupportDiagnosticError("wheel radius must be positive")
    value = float(body_v_mps) / float(radius_m)
    return value, value


def quaternion_to_rpy_wxyz(quaternion: Iterable[float]) -> tuple[float, float, float]:
    w, x, y, z = (float(value) for value in quaternion)
    roll = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y))
    pitch_sine = max(-1.0, min(1.0, 2.0 * (w * y - z * x)))
    pitch = math.asin(pitch_sine)
    yaw = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
    return roll, pitch, yaw


def _np(value: Any):
    import numpy as np

    if hasattr(value, "detach"):
        return value.detach().cpu().numpy()
    if hasattr(value, "numpy"):
        return value.numpy()
    return np.asarray(value)


def _path_robot_index(path: str) -> int:
    match = re.search(r"/robot_(\d+)/", path)
    if match is None:
        raise SupportDiagnosticError(f"contact sensor path lacks robot index: {path}")
    value = int(match.group(1))
    if value not in range(4):
        raise SupportDiagnosticError(f"contact sensor robot index is out of range: {path}")
    return value


def _phase_rows(rows: list[dict[str, Any]], phase: str) -> list[dict[str, Any]]:
    return [row for row in rows if row["phase"] == phase]


def classify_support_contact(
    metadata: dict[str, Any],
    rows: list[dict[str, Any]],
    *,
    support_force_field: str = "ground_force_norm_n",
) -> tuple[str, dict[str, Any]]:
    import numpy as np

    if support_force_field not in {"ground_force_norm_n", "net_force_norm_n"}:
        raise SupportDiagnosticError(f"unsupported support force field: {support_force_field}")
    per_type: dict[str, dict[str, Any]] = {}
    drive_rows = _phase_rows(rows, "low_speed_straight")
    control_dt = float(metadata["control_dt_s"])
    for robot_type in ("locobot", "stretch"):
        indices = [
            int(robot["robot_index"])
            for robot in metadata["robots"]
            if robot["robot_type"] == robot_type
        ]
        wheel_ground: list[float] = []
        wheel_net: list[float] = []
        nonwheel_ground: list[float] = []
        tracking: list[float] = []
        measured_wheel_speeds: list[float] = []
        computed_effort: list[float] = []
        applied_effort: list[float] = []
        sim_actuation: list[float] = []
        support_by_body: dict[str, list[float]] = {}
        motion_ratios: list[float] = []
        per_robot: list[dict[str, Any]] = []
        wheel_side_contact_rates: list[float] = []
        max_abs_roll_pitch = 0.0
        for robot_index in indices:
            sequence = [row["robots"][robot_index] for row in drive_rows]
            if not sequence:
                continue
            start = np.asarray(sequence[0]["root"]["position_xyz"][:2], dtype=np.float64)
            finish = np.asarray(sequence[-1]["root"]["position_xyz"][:2], dtype=np.float64)
            actual = float(np.linalg.norm(finish - start))
            command = sum(abs(float(robot["command_body_v_mps"])) * control_dt for robot in sequence)
            motion_ratios.append(actual / max(command, 1e-9))
            robot_tracking: list[float] = []
            robot_measured_wheel_speeds: list[float] = []
            robot_support_by_body: dict[str, list[float]] = {}
            robot_wheel_support: dict[str, list[float]] = {
                name: [] for name in sequence[0]["wheel_body_names"]
            }
            for robot in sequence:
                rpy = robot["root"]["rpy_rad"]
                max_abs_roll_pitch = max(max_abs_roll_pitch, abs(float(rpy[0])), abs(float(rpy[1])))
                for command_value, measured in zip(
                    robot["wheel_command_radps"], robot["wheel_measured_radps"]
                ):
                    error_ratio = abs(float(measured) - float(command_value)) / max(
                        abs(float(command_value)), 0.1
                    )
                    tracking.append(error_ratio)
                    robot_tracking.append(error_ratio)
                    measured_wheel_speeds.append(float(measured))
                    robot_measured_wheel_speeds.append(float(measured))
                computed_effort.extend(float(value) for value in robot.get("wheel_computed_effort_nm", []))
                applied_effort.extend(float(value) for value in robot.get("wheel_applied_effort_nm", []))
                sim_actuation.extend(
                    float(value) for value in robot.get("wheel_sim_actuation_force_nm", [])
                )
                wheel_names = set(robot["wheel_body_names"])
                for body in robot["bodies"]:
                    support = float(body[support_force_field])
                    support_by_body.setdefault(body["body_name"], []).append(support)
                    robot_support_by_body.setdefault(body["body_name"], []).append(support)
                    if body["body_name"] in wheel_names:
                        wheel_ground.append(support)
                        wheel_net.append(float(body["net_force_norm_n"]))
                        robot_wheel_support[body["body_name"]].append(support)
                    else:
                        nonwheel_ground.append(support)
            robot_wheel_rates = {
                name: float(np.mean(np.asarray(values) > 1.0)) if values else 0.0
                for name, values in robot_wheel_support.items()
            }
            wheel_side_contact_rates.extend(robot_wheel_rates.values())
            robot_ranked_support = sorted(
                (
                    {
                        "body_name": name,
                        "mean_support_force_n": float(np.mean(values)),
                        "max_support_force_n": float(np.max(values)),
                        "contact_rate_over_1n": float(np.mean(np.asarray(values) > 1.0)),
                    }
                    for name, values in robot_support_by_body.items()
                ),
                key=lambda item: (-item["mean_support_force_n"], item["body_name"]),
            )
            per_robot.append(
                {
                    "robot_index": robot_index,
                    "actual_displacement_m": actual,
                    "commanded_displacement_m": command,
                    "actual_to_commanded_displacement_ratio": actual / max(command, 1e-9),
                    "median_wheel_tracking_error_ratio": (
                        float(np.median(robot_tracking)) if robot_tracking else math.inf
                    ),
                    "wheel_measured_speed_abs_max_radps": (
                        float(np.max(np.abs(robot_measured_wheel_speeds)))
                        if robot_measured_wheel_speeds
                        else math.inf
                    ),
                    "wheel_contact_rate_over_1n_by_body": robot_wheel_rates,
                    "ranked_support_bodies": robot_ranked_support[:8],
                }
            )
        ranked_support = sorted(
            (
                {
                    "body_name": name,
                    "mean_support_force_n": float(np.mean(values)),
                    "max_support_force_n": float(np.max(values)),
                    "contact_rate_over_1n": float(np.mean(np.asarray(values) > 1.0)),
                }
                for name, values in support_by_body.items()
            ),
            key=lambda item: (-item["mean_support_force_n"], item["body_name"]),
        )
        per_type[robot_type] = {
            "robot_indices": indices,
            "support_force_field": support_force_field,
            "wheel_support_contact_rate_over_1n": (
                float(np.mean(np.asarray(wheel_ground) > 1.0)) if wheel_ground else 0.0
            ),
            "minimum_wheel_side_contact_rate_over_1n": (
                float(np.min(wheel_side_contact_rates)) if wheel_side_contact_rates else 0.0
            ),
            "wheel_support_force_mean_n": float(np.mean(wheel_ground)) if wheel_ground else 0.0,
            "wheel_support_force_max_n": float(np.max(wheel_ground)) if wheel_ground else 0.0,
            "wheel_net_force_max_n": float(np.max(wheel_net)) if wheel_net else 0.0,
            "nonwheel_support_contact_rate_over_1n": (
                float(np.mean(np.asarray(nonwheel_ground) > 1.0)) if nonwheel_ground else 0.0
            ),
            "nonwheel_support_force_max_n": (
                float(np.max(nonwheel_ground)) if nonwheel_ground else 0.0
            ),
            "median_wheel_tracking_error_ratio": (
                float(np.median(tracking)) if tracking else math.inf
            ),
            "wheel_measured_speed_abs_max_radps": (
                float(np.max(np.abs(measured_wheel_speeds)))
                if measured_wheel_speeds
                else math.inf
            ),
            "wheel_computed_effort_abs_max_nm": (
                float(np.max(np.abs(computed_effort))) if computed_effort else 0.0
            ),
            "wheel_applied_effort_abs_max_nm": (
                float(np.max(np.abs(applied_effort))) if applied_effort else 0.0
            ),
            "wheel_sim_actuation_force_abs_max_nm": (
                float(np.max(np.abs(sim_actuation))) if sim_actuation else 0.0
            ),
            "mean_actual_to_commanded_displacement_ratio": (
                float(np.mean(motion_ratios)) if motion_ratios else 0.0
            ),
            "min_actual_to_commanded_displacement_ratio": (
                float(np.min(motion_ratios)) if motion_ratios else 0.0
            ),
            "max_abs_roll_pitch_rad": max_abs_roll_pitch,
            "ranked_support_bodies": ranked_support[:8],
            "per_robot": per_robot,
        }
    views_valid = bool(metadata.get("contact_views", {}).get("all_bodies_valid")) and bool(
        metadata.get("contact_views", {}).get("wheels_valid")
    )
    locobot = per_type.get("locobot", {})
    wheel_rate = float(locobot.get("wheel_support_contact_rate_over_1n", 0.0))
    minimum_wheel_side_rate = float(
        locobot.get("minimum_wheel_side_contact_rate_over_1n", 0.0)
    )
    nonwheel_rate = float(locobot.get("nonwheel_support_contact_rate_over_1n", 0.0))
    motion_ratio = float(locobot.get("mean_actual_to_commanded_displacement_ratio", 0.0))
    if not views_valid:
        diagnosis = "FLAT_GROUND_CONTACT_VIEW_FAILURE"
    elif nonwheel_rate >= 0.01 and minimum_wheel_side_rate < 0.10 and motion_ratio < 0.25:
        diagnosis = "LOCOBOT_NONDRIVE_SUPPORT_GEOMETRY"
    elif wheel_rate >= 0.50 and motion_ratio >= 0.25:
        diagnosis = "VENDOR_WORLD_CONTACT_CONTEXT_FAILURE"
    elif wheel_rate >= 0.10 and motion_ratio < 0.25:
        diagnosis = "LOCOBOT_DRIVE_COUPLING_FAILURE"
    else:
        diagnosis = "UNRESOLVED"
    metrics = {
        "per_type": per_type,
        "thresholds": {
            "wheel_contact_absent_rate": 0.10,
            "wheel_contact_present_rate": 0.50,
            "nonwheel_support_rate": 0.01,
            "root_motion_ratio": 0.25,
            "contact_force_n": 1.0,
        },
        "support_force_field": support_force_field,
    }
    return diagnosis, metrics


def _force_records(view: Any, sensor_paths: list[str], dt: float) -> dict[str, dict[str, Any]]:
    import numpy as np

    net = _np(view.get_net_contact_forces(dt=dt)).reshape(view.sensor_count, 3)
    matrix = _np(view.get_contact_force_matrix(dt=dt)).reshape(
        view.sensor_count, view.filter_count, 3
    )
    ground = matrix.sum(axis=1)
    if not np.isfinite(net).all() or not np.isfinite(ground).all():
        raise SupportDiagnosticError("contact view returned NaN/Inf")
    return {
        path: {
            "net_force_w": net[index].tolist(),
            "net_force_norm_n": float(np.linalg.norm(net[index])),
            "ground_force_w": ground[index].tolist(),
            "ground_force_norm_n": float(np.linalg.norm(ground[index])),
        }
        for index, path in enumerate(sensor_paths)
    }


def _tick_record(
    robots: list[Any],
    robot_metadata: list[dict[str, Any]],
    all_body_view: Any,
    all_sensor_paths: list[str],
    wheel_view: Any,
    wheel_sensor_paths: list[str],
    phase: str,
    phase_tick: int,
    global_tick: int,
    command_v: float,
    wheel_commands: list[tuple[float, float]],
) -> dict[str, Any]:
    import numpy as np

    all_forces = _force_records(all_body_view, all_sensor_paths, PHYSICS_DT)
    wheel_forces = _force_records(wheel_view, wheel_sensor_paths, PHYSICS_DT)
    robot_rows: list[dict[str, Any]] = []
    for robot_index, (robot, static) in enumerate(zip(robots, robot_metadata)):
        robot.update(PHYSICS_DT)
        root_position = _np(robot.data.root_pos_w)[0].astype(np.float64)
        root_quaternion = _np(robot.data.root_quat_w)[0].astype(np.float64)
        root_linear = _np(robot.data.root_lin_vel_w)[0].astype(np.float64)
        root_angular = _np(robot.data.root_ang_vel_w)[0].astype(np.float64)
        body_positions = _np(robot.data.body_pos_w)[0].astype(np.float64)
        wheel_ids = static["wheel_joint_ids"]
        measured = _np(robot.data.joint_vel)[0, wheel_ids].astype(np.float64)
        computed_effort = _np(robot.data.computed_torque)[0, wheel_ids].astype(np.float64)
        applied_effort = _np(robot.data.applied_torque)[0, wheel_ids].astype(np.float64)
        sim_actuation = _np(robot.root_physx_view.get_dof_actuation_forces())[0, wheel_ids].astype(
            np.float64
        )
        bodies: list[dict[str, Any]] = []
        for body_id, (body_name, body_path) in enumerate(
            zip(static["body_names"], static["body_paths"])
        ):
            force = all_forces[body_path]
            record = {
                "body_id": body_id,
                "body_name": body_name,
                "body_path": body_path,
                "position_w": body_positions[body_id].tolist(),
                **force,
            }
            if body_path in wheel_forces:
                separate = wheel_forces[body_path]
                if not np.allclose(
                    force["ground_force_w"], separate["ground_force_w"], atol=1e-5, rtol=1e-5
                ):
                    raise SupportDiagnosticError(
                        f"wheel/all-body ground force views disagree for {body_path}"
                    )
            bodies.append(record)
        robot_rows.append(
            {
                "robot_index": robot_index,
                "robot_type": static["robot_type"],
                "command_body_v_mps": command_v,
                "wheel_command_radps": list(wheel_commands[robot_index]),
                "wheel_measured_radps": measured.tolist(),
                "wheel_computed_effort_nm": computed_effort.tolist(),
                "wheel_applied_effort_nm": applied_effort.tolist(),
                "wheel_sim_actuation_force_nm": sim_actuation.tolist(),
                "wheel_body_names": list(static["wheel_body_names"]),
                "root": {
                    "position_xyz": root_position.tolist(),
                    "quaternion_wxyz": root_quaternion.tolist(),
                    "rpy_rad": list(quaternion_to_rpy_wxyz(root_quaternion)),
                    "linear_velocity_xyz": root_linear.tolist(),
                    "angular_velocity_xyz": root_angular.tolist(),
                },
                "bodies": bodies,
            }
        )
    return {
        "schema_version": TRACE_SCHEMA,
        "global_tick": global_tick,
        "phase": phase,
        "phase_tick": phase_tick,
        "elapsed_s": global_tick * CONTROL_DECIMATION * PHYSICS_DT,
        "robots": robot_rows,
    }


def _run(args: argparse.Namespace) -> int:
    repository_root = Path(args.repository_root).resolve(strict=True)
    package_root = (repository_root / "isaac_marl").resolve(strict=True)
    sys.path.insert(0, str(package_root))
    if args.device != "cuda:0" or not args.headless:
        raise SupportDiagnosticError("physical diagnostic requires --device cuda:0 --headless")
    environment_root = (repository_root / "environment").resolve(strict=True)
    locobot_usd = Path(args.locobot_usd).resolve(strict=True)
    stretch_usd = Path(args.stretch_usd).resolve(strict=True)
    asset_contract_json = Path(args.asset_contract_json).resolve(strict=True)
    historical_audit_json = Path(args.historical_audit_json).resolve(strict=True)
    result_root = Path(args.result_root).resolve(strict=False)
    _validate_result_root(result_root, environment_root)
    for path in (locobot_usd, stretch_usd):
        if environment_root not in path.parents:
            raise SupportDiagnosticError(f"robot USD is not a vendor read-only input: {path}")
    vendor_pre = _vendor_integrity(repository_root)
    if not vendor_pre["exact"]:
        raise SupportDiagnosticError(f"vendor pre-integrity failed: {vendor_pre}")
    asset_contract = _strict_load(asset_contract_json)
    historical_audit = _strict_load(historical_audit_json)
    if historical_audit.get("authoritative_reviewer_diagnosis") != "UNRESOLVED":
        raise SupportDiagnosticError("historical A2B audit identity mismatch")
    result_root.mkdir(parents=True, exist_ok=False)
    trace_path = result_root / "support_contact_trace.jsonl"
    trace_handle = trace_path.open("x", encoding="utf-8", newline="\n")
    app = None
    sim = None
    robots: list[Any] = []
    rows: list[dict[str, Any]] = []
    metadata: dict[str, Any] | None = None
    physics_steps = 0
    error: str | None = None
    traceback_text: str | None = None
    try:
        from isaaclab.app import AppLauncher

        app = AppLauncher(headless=True, device=args.device).app
        import torch
        import isaaclab.sim as sim_utils
        import omni.usd
        from pxr import UsdPhysics, UsdShade
        from isaaclab.actuators import IdealPDActuatorCfg, ImplicitActuatorCfg
        from isaaclab.assets import Articulation, ArticulationCfg
        from isaacsim.core.simulation_manager import SimulationManager
        from isaac_marl.integrations.isaac3d_goal.physics_session import (
            initial_joint_positions_for_robot,
        )
        from isaac_marl.integrations.isaac3d_goal.actuation import (
            make_wheel_actuator_cfg,
            wheel_target_polarity,
        )
        from isaac_marl.integrations.isaac3d_goal.stage_overrides import (
            configure_locobot_support_collision,
            configure_stretch_base_mesh_collision,
            configure_stretch_frictionless_sphere_support,
            configure_stretch_support_collision,
        )

        sim = sim_utils.SimulationContext(
            sim_utils.SimulationCfg(dt=PHYSICS_DT, device=args.device)
        )
        ground_cfg = sim_utils.CuboidCfg(
            size=(20.0, 20.0, 0.2),
            collision_props=sim_utils.CollisionPropertiesCfg(),
            visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.3, 0.3, 0.3)),
        )
        ground_cfg.func(GROUND_PATH, ground_cfg, translation=(0.0, 0.0, -0.1))
        bindings: list[tuple[str, tuple[str, str], tuple[str, str]]] = []
        support_collision_overrides: list[dict[str, object]] = []
        for robot_index, robot_type in enumerate(ROBOT_TYPES):
            robot_contract = asset_contract["robots"][robot_type]
            wheel_names = (
                robot_contract["wheel_joint_names"]["left"],
                robot_contract["wheel_joint_names"]["right"],
            )
            wheel_body_names = tuple(
                path.split("/collisions/", 1)[0].rsplit("/", 1)[-1]
                for side in ("left", "right")
                for path in robot_contract["collision_prim_paths"]
                if side in path.lower() and "wheel" in path.lower()
            )
            if len(wheel_body_names) != 2:
                raise SupportDiagnosticError(
                    f"{robot_type} wheel-body contract did not resolve exactly twice"
                )
            asset = locobot_usd if robot_type == "locobot" else stretch_usd
            spawn_root = f"{ROBOT_ROOT}/robot_{robot_index}"
            cfg = ArticulationCfg(
                prim_path=spawn_root,
                spawn=sim_utils.UsdFileCfg(
                    usd_path=str(asset),
                    activate_contact_sensors=True,
                    rigid_props=sim_utils.RigidBodyPropertiesCfg(
                        disable_gravity=False,
                        max_depenetration_velocity=2.0,
                    ),
                    articulation_props=sim_utils.ArticulationRootPropertiesCfg(
                        enabled_self_collisions=False,
                        solver_position_iteration_count=8,
                        solver_velocity_iteration_count=2,
                    ),
                ),
                init_state=ArticulationCfg.InitialStateCfg(
                    pos=(SPAWNS_XY[robot_index][0], SPAWNS_XY[robot_index][1], 0.05),
                    rot=(1.0, 0.0, 0.0, 0.0),
                    joint_pos=initial_joint_positions_for_robot(robot_type),
                ),
                actuators={
                    "wheels": (
                        make_wheel_actuator_cfg(
                            robot_type,
                            wheel_names,
                            implicit_cfg_type=ImplicitActuatorCfg,
                            ideal_pd_cfg_type=IdealPDActuatorCfg,
                        )
                        if args.task_id in {"TERRA-019A5", "TERRA-019A6", "TERRA-019A8", "TERRA-019A9", "TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}
                        else ImplicitActuatorCfg(
                            joint_names_expr=list(wheel_names),
                            effort_limit_sim=100.0,
                            velocity_limit_sim=100.0,
                            stiffness=0.0,
                            damping=1.0e4,
                        )
                    )
                },
            )
            robots.append(Articulation(cfg))
            if (
                args.task_id in {"TERRA-019A4", "TERRA-019A5", "TERRA-019A6", "TERRA-019A8", "TERRA-019A9", "TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}
                and robot_type == "locobot"
            ):
                support_collision_overrides.append(
                    configure_locobot_support_collision(
                        stage=omni.usd.get_context().get_stage(),
                        spawn_root=spawn_root,
                        default_prim=robot_contract["default_prim"],
                        robot_key=robot_type,
                        make_uninstanceable=sim_utils.make_uninstanceable,
                        usd_physics=UsdPhysics,
                    )
                )
            elif args.task_id in {"TERRA-019A13", "TERRA-019A14"} and robot_type == "stretch":
                support_collision_overrides.append(
                    configure_stretch_support_collision(
                        stage=omni.usd.get_context().get_stage(),
                        spawn_root=spawn_root,
                        default_prim=robot_contract["default_prim"],
                        robot_key=robot_type,
                        make_uninstanceable=sim_utils.make_uninstanceable,
                        usd_physics=UsdPhysics,
                    )
                )
                if args.task_id == "TERRA-019A14":
                    support_collision_overrides.append(
                        configure_stretch_base_mesh_collision(
                            stage=omni.usd.get_context().get_stage(),
                            spawn_root=spawn_root,
                            default_prim=robot_contract["default_prim"],
                            robot_key=robot_type,
                            make_uninstanceable=sim_utils.make_uninstanceable,
                            usd_physics=UsdPhysics,
                        )
                    )
            elif args.task_id in {"TERRA-019A15", "TERRA-019A16", "TERRA-019A17"} and robot_type == "stretch":
                support_collision_overrides.append(
                    configure_stretch_frictionless_sphere_support(
                        stage=omni.usd.get_context().get_stage(),
                        spawn_root=spawn_root,
                        default_prim=robot_contract["default_prim"],
                        robot_key=robot_type,
                        material_path="/World/TERRA019A2C/Materials/stretch_caster_3",
                        material_cfg=sim_utils.RigidBodyMaterialCfg(
                            static_friction=0.0,
                            dynamic_friction=0.0,
                            restitution=0.0,
                            friction_combine_mode="min",
                            restitution_combine_mode="min",
                        ),
                        make_uninstanceable=sim_utils.make_uninstanceable,
                        bind_physics_material=sim_utils.bind_physics_material,
                        usd_physics=UsdPhysics,
                        usd_shade=UsdShade,
                    )
                )
                support_collision_overrides.append(
                    configure_stretch_base_mesh_collision(
                        stage=omni.usd.get_context().get_stage(),
                        spawn_root=spawn_root,
                        default_prim=robot_contract["default_prim"],
                        robot_key=robot_type,
                        make_uninstanceable=sim_utils.make_uninstanceable,
                        usd_physics=UsdPhysics,
                    )
                )
            bindings.append((robot_type, wheel_names, wheel_body_names))
        sim.reset()
        for _ in range(10):
            sim.step(render=False)
            physics_steps += 1
            for robot in robots:
                robot.update(PHYSICS_DT)
        robot_metadata: list[dict[str, Any]] = []
        all_body_paths: list[str] = []
        wheel_body_paths: list[str] = []
        for robot_index, (robot, binding) in enumerate(zip(robots, bindings)):
            robot_type, wheel_names, wheel_body_names = binding
            wheel_ids, resolved_names = robot.find_joints(list(wheel_names), preserve_order=True)
            if list(resolved_names) != list(wheel_names) or len(wheel_ids) != 2:
                raise SupportDiagnosticError(
                    f"robot {robot_index} wheel joint resolution mismatch: {resolved_names}"
                )
            body_paths = [str(path) for path in robot.root_physx_view.link_paths[0]]
            body_names = list(robot.body_names)
            if len(body_paths) != len(body_names):
                raise SupportDiagnosticError(f"robot {robot_index} body path/name count mismatch")
            wheel_body_ids, resolved_bodies = robot.find_bodies(
                list(wheel_body_names), preserve_order=True
            )
            if list(resolved_bodies) != list(wheel_body_names) or len(wheel_body_ids) != 2:
                raise SupportDiagnosticError(
                    f"robot {robot_index} wheel body resolution mismatch: {resolved_bodies}"
                )
            resolved_wheel_paths = [body_paths[int(index)] for index in wheel_body_ids]
            actuator = robot.actuators["wheels"]
            all_body_paths.extend(body_paths)
            wheel_body_paths.extend(resolved_wheel_paths)
            robot_metadata.append(
                {
                    "robot_index": robot_index,
                    "robot_type": robot_type,
                    "spawn_xy": list(SPAWNS_XY[robot_index]),
                    "body_names": body_names,
                    "body_paths": body_paths,
                    "wheel_joint_names": list(wheel_names),
                    "wheel_joint_ids": [int(value) for value in wheel_ids],
                    "wheel_body_names": list(wheel_body_names),
                    "wheel_body_paths": resolved_wheel_paths,
                    "wheel_actuator": {
                        "class_name": type(actuator).__name__,
                        "implicit": bool(actuator.is_implicit_model),
                        "stiffness": _np(actuator.stiffness)[0].tolist(),
                        "damping": _np(actuator.damping)[0].tolist(),
                        "armature": _np(actuator.armature)[0].tolist(),
                        "effort_limit": _np(actuator.effort_limit)[0].tolist(),
                        "effort_limit_sim": _np(actuator.effort_limit_sim)[0].tolist(),
                        "velocity_limit_sim": _np(actuator.velocity_limit_sim)[0].tolist(),
                    },
                    "configured_wheel_radius_m": WHEEL_RADII_M[robot_index],
                    "configured_wheel_base_m": WHEEL_BASES_M[robot_index],
                    "total_mass_kg": float(_np(robot.root_physx_view.get_masses())[0].sum()),
                }
            )
        sim_view = SimulationManager.get_physics_sim_view()
        all_body_view = sim_view.create_rigid_contact_view(
            f"{ROBOT_ROOT}/robot_*/*",
            filter_patterns=[GROUND_PATH],
            max_contact_data_count=32768,
        )
        wheel_view = sim_view.create_rigid_contact_view(
            f"{ROBOT_ROOT}/robot_*/*wheel",
            filter_patterns=[GROUND_PATH],
            max_contact_data_count=4096,
        )
        if not all_body_view.check() or not wheel_view.check():
            raise SupportDiagnosticError("flat-ground rigid contact view check failed")
        all_sensor_paths = list(all_body_view.sensor_paths)
        wheel_sensor_paths = list(wheel_view.sensor_paths)
        if set(all_sensor_paths) != set(all_body_paths):
            missing = sorted(set(all_body_paths) - set(all_sensor_paths))
            extra = sorted(set(all_sensor_paths) - set(all_body_paths))
            raise SupportDiagnosticError(
                f"all-body contact view mismatch: missing={missing}, extra={extra}"
            )
        if set(wheel_sensor_paths) != set(wheel_body_paths) or len(wheel_sensor_paths) != 8:
            raise SupportDiagnosticError(
                f"wheel contact view mismatch: {wheel_sensor_paths} != {wheel_body_paths}"
            )
        if all_body_view.filter_count != 1 or wheel_view.filter_count != 1:
            raise SupportDiagnosticError("flat ground must resolve as exactly one contact filter")
        metadata = {
            "schema_version": METADATA_SCHEMA,
            "task_id": args.task_id,
            "created_utc": _utc_now(),
            "host": socket.gethostname(),
            "device": args.device,
            "headless": True,
            "physics_dt_s": PHYSICS_DT,
            "control_decimation": CONTROL_DECIMATION,
            "control_dt_s": PHYSICS_DT * CONTROL_DECIMATION,
            "phases": [
                {"name": name, "body_v_mps": velocity, "ticks": ticks}
                for name, velocity, ticks in PHASES
            ],
            "ground": {"path": GROUND_PATH, "size_m": [20.0, 20.0, 0.2], "top_z_m": 0.0},
            "robots": robot_metadata,
            "contact_views": {
                "all_bodies_valid": True,
                "all_body_sensor_count": int(all_body_view.sensor_count),
                "all_body_sensor_paths": all_sensor_paths,
                "all_body_filter_count": int(all_body_view.filter_count),
                "all_body_filter_paths": list(all_body_view.filter_paths),
                "wheels_valid": True,
                "wheel_sensor_count": int(wheel_view.sensor_count),
                "wheel_sensor_paths": wheel_sensor_paths,
                "wheel_filter_count": int(wheel_view.filter_count),
                "wheel_filter_paths": list(wheel_view.filter_paths),
            },
            "inputs": {
                "locobot_usd": str(locobot_usd),
                "locobot_usd_sha256": _hash_file(locobot_usd),
                "stretch_usd": str(stretch_usd),
                "stretch_usd_sha256": _hash_file(stretch_usd),
                "asset_contract_json": str(asset_contract_json),
                "asset_contract_sha256": _hash_file(asset_contract_json),
                "historical_audit_json": str(historical_audit_json),
                "historical_audit_sha256": _hash_file(historical_audit_json),
            },
            "historical_vendor_world": historical_audit["fleet_evidence"],
            "support_collision_overrides": support_collision_overrides,
            "vendor_pre": vendor_pre,
            "production_hashes": {
                "physics_session.py": _hash_file(
                    repository_root
                    / "isaac_marl/isaac_marl/integrations/isaac3d_goal/physics_session.py"
                ),
                "actuation.py": _hash_file(
                    repository_root
                    / "isaac_marl/isaac_marl/integrations/isaac3d_goal/actuation.py"
                ),
                "stage_overrides.py": _hash_file(
                    repository_root
                    / "isaac_marl/isaac_marl/integrations/isaac3d_goal/stage_overrides.py"
                ),
                "probe_isaac3d_drive_coupling.py": _hash_file(
                    repository_root / "isaac_marl/tools/probe_isaac3d_drive_coupling.py"
                ),
            },
            "runtime_counts": {
                "fresh_isaac_processes": 1,
                "vendor_worlds_loaded": 0,
                "production_drive_changes": (
                    13 if args.task_id == "TERRA-019A17"
                    else 12 if args.task_id == "TERRA-019A16"
                    else 11 if args.task_id == "TERRA-019A15"
                    else 10 if args.task_id == "TERRA-019A14"
                    else 9 if args.task_id == "TERRA-019A13"
                    else 8 if args.task_id == "TERRA-019A12"
                    else 7 if args.task_id == "TERRA-019A11"
                    else 6 if args.task_id == "TERRA-019A10"
                    else 5 if args.task_id == "TERRA-019A9"
                    else 4 if args.task_id == "TERRA-019A8"
                    else 3 if args.task_id == "TERRA-019A6"
                    else 2 if args.task_id == "TERRA-019A5" else 1 if args.task_id == "TERRA-019A4" else 0
                ),
                "task_actuation_changes": 1 if args.task_id == "TERRA-019A5" else 0,
                "task_stabilization_changes": 1 if args.task_id == "TERRA-019A6" else 0,
                "task_stretch_drive_changes": 1 if args.task_id == "TERRA-019A8" else 0,
                "task_stretch_gain_changes": 1 if args.task_id == "TERRA-019A9" else 0,
                "task_stretch_effort_changes": 1 if args.task_id == "TERRA-019A10" else 0,
                "task_stretch_polarity_changes": 1 if args.task_id == "TERRA-019A11" else 0,
                "task_stretch_right_polarity_changes": 1 if args.task_id == "TERRA-019A12" else 0,
                "task_stretch_support_changes": 1 if args.task_id == "TERRA-019A13" else 0,
                "task_stretch_base_mesh_changes": 1 if args.task_id == "TERRA-019A14" else 0,
                "task_stretch_frictionless_support_changes": 1 if args.task_id == "TERRA-019A15" else 0,
                "task_stretch_damping2_changes": 1 if args.task_id == "TERRA-019A16" else 0,
                "task_stretch_same_sign_changes": 1 if args.task_id == "TERRA-019A17" else 0,
                "root_pose_writes_after_reset": 0,
                "external_2d_vendor_environments": 0,
                "optimizer_steps": 0,
            },
        }
        _write_json_exclusive(result_root / "metadata.json", metadata)
        global_tick = 0
        for phase_name, command_v, ticks in PHASES:
            for phase_tick in range(ticks):
                wheel_commands: list[tuple[float, float]] = []
                for robot_index, (robot, static) in enumerate(zip(robots, robot_metadata)):
                    body_targets = wheel_targets(command_v, WHEEL_RADII_M[robot_index])
                    polarity = wheel_target_polarity(static["robot_type"])
                    targets = tuple(
                        target * sign for target, sign in zip(body_targets, polarity)
                    )
                    wheel_commands.append(targets)
                    target_tensor = torch.tensor(
                        [list(targets)], dtype=torch.float32, device=args.device
                    )
                    robot.set_joint_velocity_target(
                        target_tensor, joint_ids=list(static["wheel_joint_ids"])
                    )
                for _ in range(CONTROL_DECIMATION):
                    for robot in robots:
                        robot.write_data_to_sim()
                    sim.step(render=False)
                    physics_steps += 1
                    for robot in robots:
                        robot.update(PHYSICS_DT)
                global_tick += 1
                row = _tick_record(
                    robots,
                    robot_metadata,
                    all_body_view,
                    all_sensor_paths,
                    wheel_view,
                    wheel_sensor_paths,
                    phase_name,
                    phase_tick,
                    global_tick,
                    command_v,
                    wheel_commands,
                )
                trace_handle.write(
                    json.dumps(_jsonable(row), ensure_ascii=True, sort_keys=True, allow_nan=False)
                    + "\n"
                )
                trace_handle.flush()
                rows.append(row)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        traceback_text = traceback.format_exc()
    finally:
        trace_handle.close()
    vendor_post = _vendor_integrity(repository_root)
    if not vendor_post["exact"]:
        error = error or "vendor post-integrity failed"
    if metadata is None:
        diagnosis, metrics = "UNRESOLVED", {}
    else:
        diagnosis, metrics = classify_support_contact(
            metadata,
            rows,
            support_force_field=(
                "net_force_norm_n"
                if args.task_id
                in {"TERRA-019A4", "TERRA-019A5", "TERRA-019A6", "TERRA-019A8", "TERRA-019A9", "TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}
                else "ground_force_norm_n"
            ),
        )
    expected_rows = sum(ticks for _, _, ticks in PHASES)
    phase_counts = {
        name: sum(row["phase"] == name for row in rows) for name, _, _ in PHASES
    }
    a5_acceptance = None
    if args.task_id == "TERRA-019A5":
        locobot_metrics = metrics.get("per_type", {}).get("locobot", {})
        per_robot_metrics = locobot_metrics.get("per_robot", [])
        actuator_contract = (
            metadata is not None
            and len(metadata.get("robots", [])) == 4
            and all(
                not bool(metadata["robots"][index]["wheel_actuator"]["implicit"])
                for index in range(3)
            )
            and bool(metadata["robots"][3]["wheel_actuator"]["implicit"])
        )
        effort_telemetry_complete = all(
            len(robot.get(field, [])) == 2
            for row in rows
            for robot in row.get("robots", [])
            for field in (
                "wheel_computed_effort_nm",
                "wheel_applied_effort_nm",
                "wheel_sim_actuation_force_nm",
            )
        )
        minimum_motion_ratio = min(
            (
                float(robot["actual_to_commanded_displacement_ratio"])
                for robot in per_robot_metrics
            ),
            default=0.0,
        )
        minimum_wheel_contact_rate = float(
            locobot_metrics.get("minimum_wheel_side_contact_rate_over_1n", 0.0)
        )
        a5_acceptance = {
            "actuator_contract": actuator_contract,
            "effort_telemetry_complete": effort_telemetry_complete,
            "minimum_locobot_motion_ratio": minimum_motion_ratio,
            "minimum_locobot_wheel_side_contact_rate_over_1n": minimum_wheel_contact_rate,
            "motion_ratio_threshold": 0.25,
            "wheel_contact_rate_threshold": 0.5,
            "passed": (
                actuator_contract
                and effort_telemetry_complete
                and len(per_robot_metrics) == 3
                and minimum_motion_ratio >= 0.25
                and minimum_wheel_contact_rate >= 0.5
            ),
        }
    a6_acceptance = None
    if args.task_id == "TERRA-019A6":
        locobot_metrics = metrics.get("per_type", {}).get("locobot", {})
        per_robot_metrics = locobot_metrics.get("per_robot", [])
        actuator_contract = (
            metadata is not None
            and len(metadata.get("robots", [])) == 4
            and all(
                not bool(metadata["robots"][index]["wheel_actuator"]["implicit"])
                and len(metadata["robots"][index]["wheel_actuator"]["armature"]) == 2
                and all(
                    abs(float(value) - 0.01) <= 1.0e-8
                    for value in metadata["robots"][index]["wheel_actuator"]["armature"]
                )
                for index in range(3)
            )
            and bool(metadata["robots"][3]["wheel_actuator"]["implicit"])
        )
        support_override_contract = (
            metadata is not None
            and len(metadata.get("support_collision_overrides", [])) == 3
            and all(
                record.get("spawn_root") == f"{ROBOT_ROOT}/robot_{index}"
                and str(record.get("collision_path", "")).startswith(
                    f"{ROBOT_ROOT}/robot_{index}/"
                )
                and record.get("instance_proxy_after") is False
                and record.get("collision_enabled_after") is False
                for index, record in enumerate(metadata.get("support_collision_overrides", []))
            )
        )
        effort_telemetry_complete = all(
            len(robot.get(field, [])) == 2
            for row in rows
            for robot in row.get("robots", [])
            for field in (
                "wheel_computed_effort_nm",
                "wheel_applied_effort_nm",
                "wheel_sim_actuation_force_nm",
            )
        )
        effort_differences = [
            abs(float(applied) - float(simulated))
            for row in rows
            for robot in row.get("robots", [])[:3]
            for applied, simulated in zip(
                robot.get("wheel_applied_effort_nm", []),
                robot.get("wheel_sim_actuation_force_nm", []),
            )
        ]
        effort_difference_max = max(effort_differences, default=math.inf)
        minimum_motion_ratio = min(
            (
                float(robot["actual_to_commanded_displacement_ratio"])
                for robot in per_robot_metrics
            ),
            default=0.0,
        )
        minimum_wheel_contact_rate = float(
            locobot_metrics.get("minimum_wheel_side_contact_rate_over_1n", 0.0)
        )
        maximum_measured_speed = float(
            locobot_metrics.get("wheel_measured_speed_abs_max_radps", math.inf)
        )
        maximum_median_tracking_error = max(
            (
                float(robot["median_wheel_tracking_error_ratio"])
                for robot in per_robot_metrics
            ),
            default=math.inf,
        )
        a6_acceptance = {
            "actuator_contract": actuator_contract,
            "support_override_contract": support_override_contract,
            "effort_telemetry_complete": effort_telemetry_complete,
            "applied_vs_sim_effort_max_abs_difference_nm": effort_difference_max,
            "minimum_locobot_motion_ratio": minimum_motion_ratio,
            "minimum_locobot_wheel_side_contact_rate_over_1n": minimum_wheel_contact_rate,
            "maximum_locobot_wheel_measured_speed_abs_radps": maximum_measured_speed,
            "maximum_locobot_median_wheel_tracking_error_ratio": maximum_median_tracking_error,
            "motion_ratio_threshold": 0.25,
            "wheel_contact_rate_threshold": 0.5,
            "wheel_measured_speed_abs_limit_radps": 5.0,
            "median_wheel_tracking_error_ratio_limit": 0.5,
            "passed": (
                actuator_contract
                and support_override_contract
                and effort_telemetry_complete
                and effort_difference_max == 0.0
                and len(per_robot_metrics) == 3
                and minimum_motion_ratio >= 0.25
                and minimum_wheel_contact_rate >= 0.5
                and maximum_measured_speed <= 5.0
                and maximum_median_tracking_error <= 0.5
            ),
        }
    a8_acceptance = None
    a9_acceptance = None
    a10_acceptance = None
    a11_acceptance = None
    a12_acceptance = None
    a13_acceptance = None
    a14_acceptance = None
    a15_acceptance = None
    a16_acceptance = None
    a17_acceptance = None
    if args.task_id in {"TERRA-019A8", "TERRA-019A9", "TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}:
        expected_stretch_damping = 0.25 if args.task_id == "TERRA-019A8" else 2.0 if args.task_id in {"TERRA-019A16", "TERRA-019A17"} else 1.0
        expected_stretch_effort = 2.0 if args.task_id in {"TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"} else 1.0
        locobot_metrics = metrics.get("per_type", {}).get("locobot", {})
        stretch_metrics = metrics.get("per_type", {}).get("stretch", {})
        locobot_robots = locobot_metrics.get("per_robot", [])
        stretch_robots = stretch_metrics.get("per_robot", [])
        actuator_contract = (
            metadata is not None
            and len(metadata.get("robots", [])) == 4
            and all(
                not bool(robot["wheel_actuator"]["implicit"])
                and robot["wheel_actuator"]["damping"]
                == (
                    [0.25, 0.25]
                    if index < 3
                    else [expected_stretch_damping, expected_stretch_damping]
                )
                and robot["wheel_actuator"]["effort_limit"]
                == ([1.0, 1.0] if index < 3 else [expected_stretch_effort] * 2)
                and robot["wheel_actuator"]["effort_limit_sim"]
                == ([1.0, 1.0] if index < 3 else [expected_stretch_effort] * 2)
                and robot["wheel_actuator"]["stiffness"] == [0.0, 0.0]
                and all(
                    abs(float(value) - 0.01) <= 1.0e-8
                    for value in robot["wheel_actuator"]["armature"]
                )
                for index, robot in enumerate(metadata["robots"])
            )
        )
        override_records = (
            [] if metadata is None else metadata.get("support_collision_overrides", [])
        )
        support_override_contract = (
            len(override_records) == (5 if args.task_id in {"TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"} else 4 if args.task_id == "TERRA-019A13" else 3)
            and all(
                record.get("spawn_root") == f"{ROBOT_ROOT}/robot_{index}"
                and str(record.get("collision_path", "")).startswith(
                    f"{ROBOT_ROOT}/robot_{index}/"
                )
                and record.get("instance_proxy_after") is False
                and record.get("collision_enabled_after") is False
                for index, record in enumerate(override_records[:3])
            )
            and (
                args.task_id not in {"TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}
                or (
                    override_records[3].get("spawn_root") == f"{ROBOT_ROOT}/robot_3"
                    and override_records[3].get("collision_path")
                    == f"{ROBOT_ROOT}/robot_3/base_link/collisions/mesh_1/sphere"
                    and override_records[3].get("instance_proxy_after") is False
                    and override_records[3].get("collision_enabled_after")
                    is (True if args.task_id in {"TERRA-019A15", "TERRA-019A16", "TERRA-019A17"} else False)
                    and (
                        args.task_id not in {"TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}
                        or (
                            override_records[3].get("physics_material_path")
                            == "/World/TERRA019A2C/Materials/stretch_caster_3"
                            and override_records[3].get("physics:staticFriction") == 0.0
                            and override_records[3].get("physics:dynamicFriction") == 0.0
                            and override_records[3].get("physics:restitution") == 0.0
                            and override_records[3].get("physxMaterial:frictionCombineMode") == "min"
                            and override_records[3].get("physxMaterial:restitutionCombineMode") == "min"
                        )
                    )
                )
            )
            and (
                args.task_id not in {"TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}
                or (
                    override_records[4].get("spawn_root") == f"{ROBOT_ROOT}/robot_3"
                    and override_records[4].get("collision_path")
                    == f"{ROBOT_ROOT}/robot_3/base_link/collisions/base_link/node_STL_BINARY_"
                    and override_records[4].get("instance_proxy_after") is False
                    and override_records[4].get("collision_enabled_after") is False
                )
            )
        )
        effort_telemetry_complete = all(
            len(robot.get(field, [])) == 2
            for row in rows
            for robot in row.get("robots", [])
            for field in (
                "wheel_computed_effort_nm",
                "wheel_applied_effort_nm",
                "wheel_sim_actuation_force_nm",
            )
        )
        effort_difference_max = max(
            (
                abs(float(applied) - float(simulated))
                for row in rows
                for robot in row.get("robots", [])
                for applied, simulated in zip(
                    robot.get("wheel_applied_effort_nm", []),
                    robot.get("wheel_sim_actuation_force_nm", []),
                )
            ),
            default=math.inf,
        )
        locobot_minimum_motion = min(
            (
                float(robot["actual_to_commanded_displacement_ratio"])
                for robot in locobot_robots
            ),
            default=0.0,
        )
        locobot_maximum_error = max(
            (float(robot["median_wheel_tracking_error_ratio"]) for robot in locobot_robots),
            default=math.inf,
        )
        stretch_motion = (
            float(stretch_robots[0]["actual_to_commanded_displacement_ratio"])
            if len(stretch_robots) == 1
            else 0.0
        )
        stretch_error = (
            float(stretch_robots[0]["median_wheel_tracking_error_ratio"])
            if len(stretch_robots) == 1
            else math.inf
        )
        locobot_contact = float(
            locobot_metrics.get("minimum_wheel_side_contact_rate_over_1n", 0.0)
        )
        stretch_contact = float(
            stretch_metrics.get("minimum_wheel_side_contact_rate_over_1n", 0.0)
        )
        locobot_speed = float(
            locobot_metrics.get("wheel_measured_speed_abs_max_radps", math.inf)
        )
        stretch_speed = float(
            stretch_metrics.get("wheel_measured_speed_abs_max_radps", math.inf)
        )
        stretch_roll_pitch = float(
            stretch_metrics.get("max_abs_roll_pitch_rad", math.inf)
        )
        polarity_contract = args.task_id not in {"TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"} or all(
            (
                all(float(value) > 0.0 for value in robot["wheel_command_radps"])
                if robot["robot_type"] == "locobot"
                else (
                    all(float(value) < 0.0 for value in robot["wheel_command_radps"])
                    if args.task_id == "TERRA-019A11"
                    else all(float(value) > 0.0 for value in robot["wheel_command_radps"])
                    if args.task_id == "TERRA-019A17"
                    else (
                        float(robot["wheel_command_radps"][0]) < 0.0
                        and float(robot["wheel_command_radps"][1]) > 0.0
                    )
                )
            )
            for row in rows
            if row["phase"] == "low_speed_straight"
            for robot in row["robots"]
        )
        task_acceptance = {
            "actuator_contract": actuator_contract,
            "polarity_contract": polarity_contract,
            "support_override_contract": support_override_contract,
            "effort_telemetry_complete": effort_telemetry_complete,
            "applied_vs_sim_effort_max_abs_difference_nm": effort_difference_max,
            "minimum_locobot_motion_ratio": locobot_minimum_motion,
            "minimum_locobot_wheel_side_contact_rate_over_1n": locobot_contact,
            "maximum_locobot_wheel_measured_speed_abs_radps": locobot_speed,
            "maximum_locobot_median_wheel_tracking_error_ratio": locobot_maximum_error,
            "stretch_motion_ratio": stretch_motion,
            "minimum_stretch_wheel_side_contact_rate_over_1n": stretch_contact,
            "maximum_stretch_wheel_measured_speed_abs_radps": stretch_speed,
            "stretch_median_wheel_tracking_error_ratio": stretch_error,
            "maximum_stretch_abs_roll_pitch_rad": stretch_roll_pitch,
            "motion_ratio_threshold": 0.25,
            "wheel_contact_rate_threshold": 0.5,
            "wheel_measured_speed_abs_limit_radps": 5.0,
            "median_wheel_tracking_error_ratio_limit": 0.5,
            "stretch_abs_roll_pitch_limit_rad": 0.2,
            "passed": (
                actuator_contract
                and polarity_contract
                and support_override_contract
                and effort_telemetry_complete
                and effort_difference_max == 0.0
                and len(locobot_robots) == 3
                and len(stretch_robots) == 1
                and locobot_minimum_motion >= 0.25
                and locobot_contact >= 0.5
                and locobot_speed <= 5.0
                and locobot_maximum_error <= 0.5
                and stretch_motion >= 0.25
                and stretch_contact >= 0.5
                and stretch_speed <= 5.0
                and stretch_error <= 0.5
                and stretch_roll_pitch <= 0.2
            ),
        }
        if args.task_id == "TERRA-019A8":
            a8_acceptance = task_acceptance
        elif args.task_id == "TERRA-019A9":
            a9_acceptance = task_acceptance
        elif args.task_id == "TERRA-019A10":
            a10_acceptance = task_acceptance
        elif args.task_id == "TERRA-019A11":
            a11_acceptance = task_acceptance
        elif args.task_id == "TERRA-019A12":
            a12_acceptance = task_acceptance
        elif args.task_id == "TERRA-019A13":
            a13_acceptance = task_acceptance
        elif args.task_id == "TERRA-019A14":
            a14_acceptance = task_acceptance
        elif args.task_id == "TERRA-019A15":
            a15_acceptance = task_acceptance
        elif args.task_id == "TERRA-019A16":
            a16_acceptance = task_acceptance
        else:
            a17_acceptance = task_acceptance
    complete = (
        error is None
        and len(rows) == expected_rows
        and phase_counts == {name: ticks for name, _, ticks in PHASES}
        and diagnosis in DIAGNOSES[:-1]
        and vendor_post["exact"]
        and (a5_acceptance is None or a5_acceptance["passed"])
        and (a6_acceptance is None or a6_acceptance["passed"])
        and (a8_acceptance is None or a8_acceptance["passed"])
        and (a9_acceptance is None or a9_acceptance["passed"])
        and (a10_acceptance is None or a10_acceptance["passed"])
        and (a11_acceptance is None or a11_acceptance["passed"])
        and (a12_acceptance is None or a12_acceptance["passed"])
        and (a13_acceptance is None or a13_acceptance["passed"])
        and (a14_acceptance is None or a14_acceptance["passed"])
        and (a15_acceptance is None or a15_acceptance["passed"])
        and (a16_acceptance is None or a16_acceptance["passed"])
        and (a17_acceptance is None or a17_acceptance["passed"])
    )
    summary = {
        "schema_version": SUMMARY_SCHEMA,
        "task_id": args.task_id,
        "status": "PASS" if complete else "PARTIAL",
        "diagnosis": diagnosis,
        "diagnosis_count": 1,
        "allowed_diagnosis": diagnosis in DIAGNOSES,
        "a5_acceptance": a5_acceptance,
        "a6_acceptance": a6_acceptance,
        "a8_acceptance": a8_acceptance,
        "a9_acceptance": a9_acceptance,
        "a10_acceptance": a10_acceptance,
        "a11_acceptance": a11_acceptance,
        "a12_acceptance": a12_acceptance,
        "a13_acceptance": a13_acceptance,
        "a14_acceptance": a14_acceptance,
        "a15_acceptance": a15_acceptance,
        "a16_acceptance": a16_acceptance,
        "a17_acceptance": a17_acceptance,
        "metrics": metrics,
        "trace_rows": len(rows),
        "expected_trace_rows": expected_rows,
        "phase_counts": phase_counts,
        "physics_steps": physics_steps,
        "articulation_count": len(robots),
        "wheel_sensor_count": (
            0 if metadata is None else metadata["contact_views"]["wheel_sensor_count"]
        ),
        "all_body_sensor_count": (
            0 if metadata is None else metadata["contact_views"]["all_body_sensor_count"]
        ),
        "error": error,
        "traceback": traceback_text,
        "vendor_pre": vendor_pre,
        "vendor_post": vendor_post,
        "metadata_sha256": (
            _hash_file(result_root / "metadata.json")
            if (result_root / "metadata.json").is_file()
            else None
        ),
        "trace_sha256": _hash_file(trace_path),
        "created_utc": _utc_now(),
    }
    _write_json_exclusive(result_root / "summary.json", summary)
    print(
        json.dumps(
            {
                "status": summary["status"],
                "diagnosis": diagnosis,
                "trace_rows": len(rows),
                "physics_steps": physics_steps,
                "result_root": result_root.as_posix(),
                "error": error,
            },
            sort_keys=True,
            allow_nan=False,
        ),
        flush=True,
    )
    sys.stdout.flush()
    os._exit(0 if complete else 2)


def verify_result(result_root: Path) -> dict[str, Any]:
    root = result_root.resolve(strict=True)
    metadata = _strict_load(root / "metadata.json")
    summary = _strict_load(root / "summary.json")
    rows = _read_trace(root / "support_contact_trace.jsonl")
    if metadata.get("schema_version") != METADATA_SCHEMA:
        raise SupportDiagnosticError("metadata schema mismatch")
    if summary.get("schema_version") != SUMMARY_SCHEMA:
        raise SupportDiagnosticError("summary schema mismatch")
    expected_rows = sum(ticks for _, _, ticks in PHASES)
    if len(rows) != expected_rows or summary.get("trace_rows") != expected_rows:
        raise SupportDiagnosticError("trace row count mismatch")
    expected_counts = {name: ticks for name, _, ticks in PHASES}
    actual_counts = {name: sum(row["phase"] == name for row in rows) for name in expected_counts}
    if actual_counts != expected_counts or summary.get("phase_counts") != expected_counts:
        raise SupportDiagnosticError("phase counts mismatch")
    body_names = [robot["body_names"] for robot in metadata["robots"]]
    for row_index, row in enumerate(rows):
        if row.get("schema_version") != TRACE_SCHEMA or len(row.get("robots", [])) != 4:
            raise SupportDiagnosticError(f"trace row {row_index} shape/schema mismatch")
        for robot_index, robot in enumerate(row["robots"]):
            if robot["robot_index"] != robot_index:
                raise SupportDiagnosticError(f"trace row {row_index} robot order mismatch")
            if len(robot["wheel_command_radps"]) != 2 or len(robot["wheel_measured_radps"]) != 2:
                raise SupportDiagnosticError(f"trace row {row_index} wheel shape mismatch")
            if metadata.get("task_id") in {"TERRA-019A5", "TERRA-019A6", "TERRA-019A8", "TERRA-019A9", "TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}:
                for field in (
                    "wheel_computed_effort_nm",
                    "wheel_applied_effort_nm",
                    "wheel_sim_actuation_force_nm",
                ):
                    if len(robot.get(field, [])) != 2:
                        raise SupportDiagnosticError(
                            f"trace row {row_index} {field} shape mismatch"
                        )
            if [body["body_name"] for body in robot["bodies"]] != body_names[robot_index]:
                raise SupportDiagnosticError(f"trace row {row_index} body order mismatch")
    if summary.get("diagnosis") not in DIAGNOSES or summary.get("diagnosis_count") != 1:
        raise SupportDiagnosticError("summary diagnosis contract mismatch")
    if summary.get("metadata_sha256") != _hash_file(root / "metadata.json"):
        raise SupportDiagnosticError("metadata hash mismatch")
    if summary.get("trace_sha256") != _hash_file(root / "support_contact_trace.jsonl"):
        raise SupportDiagnosticError("trace hash mismatch")
    if not summary.get("vendor_pre", {}).get("exact") or not summary.get("vendor_post", {}).get(
        "exact"
    ):
        raise SupportDiagnosticError("persisted vendor integrity is not exact")
    if metadata.get("task_id") == "TERRA-019A5":
        acceptance = summary.get("a5_acceptance")
        if not isinstance(acceptance, dict):
            raise SupportDiagnosticError("A5 acceptance evidence is missing")
        if summary.get("status") == "PASS" and not acceptance.get("passed"):
            raise SupportDiagnosticError("A5 PASS lacks physical acceptance")
        if acceptance.get("passed") and (
            float(acceptance.get("minimum_locobot_motion_ratio", 0.0)) < 0.25
            or float(
                acceptance.get("minimum_locobot_wheel_side_contact_rate_over_1n", 0.0)
            )
            < 0.5
        ):
            raise SupportDiagnosticError("A5 acceptance thresholds are inconsistent")
    if metadata.get("task_id") == "TERRA-019A6":
        acceptance = summary.get("a6_acceptance")
        if not isinstance(acceptance, dict):
            raise SupportDiagnosticError("A6 acceptance evidence is missing")
        if summary.get("status") == "PASS" and not acceptance.get("passed"):
            raise SupportDiagnosticError("A6 PASS lacks physical acceptance")
        if acceptance.get("passed") and (
            not acceptance.get("actuator_contract")
            or not acceptance.get("support_override_contract")
            or not acceptance.get("effort_telemetry_complete")
            or float(acceptance.get("applied_vs_sim_effort_max_abs_difference_nm", math.inf))
            != 0.0
            or float(acceptance.get("minimum_locobot_motion_ratio", 0.0)) < 0.25
            or float(
                acceptance.get("minimum_locobot_wheel_side_contact_rate_over_1n", 0.0)
            )
            < 0.5
            or float(
                acceptance.get("maximum_locobot_wheel_measured_speed_abs_radps", math.inf)
            )
            > 5.0
            or float(
                acceptance.get("maximum_locobot_median_wheel_tracking_error_ratio", math.inf)
            )
            > 0.5
        ):
            raise SupportDiagnosticError("A6 acceptance thresholds are inconsistent")
    if metadata.get("task_id") in {"TERRA-019A8", "TERRA-019A9", "TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}:
        task_label = {
            "TERRA-019A8": "A8",
            "TERRA-019A9": "A9",
            "TERRA-019A10": "A10",
            "TERRA-019A11": "A11",
            "TERRA-019A12": "A12",
            "TERRA-019A13": "A13",
            "TERRA-019A14": "A14",
            "TERRA-019A15": "A15",
            "TERRA-019A16": "A16",
            "TERRA-019A17": "A17",
        }[metadata["task_id"]]
        acceptance = summary.get(f"{task_label.lower()}_acceptance")
        if not isinstance(acceptance, dict):
            raise SupportDiagnosticError(f"{task_label} acceptance evidence is missing")
        if summary.get("status") == "PASS" and not acceptance.get("passed"):
            raise SupportDiagnosticError(f"{task_label} PASS lacks physical acceptance")
        if acceptance.get("passed") and (
            not acceptance.get("actuator_contract")
            or (task_label in {"A11", "A12", "A13", "A14", "A15", "A16", "A17"} and not acceptance.get("polarity_contract"))
            or not acceptance.get("support_override_contract")
            or not acceptance.get("effort_telemetry_complete")
            or float(acceptance.get("applied_vs_sim_effort_max_abs_difference_nm", math.inf))
            != 0.0
            or float(acceptance.get("minimum_locobot_motion_ratio", 0.0)) < 0.25
            or float(
                acceptance.get("minimum_locobot_wheel_side_contact_rate_over_1n", 0.0)
            )
            < 0.5
            or float(
                acceptance.get("maximum_locobot_wheel_measured_speed_abs_radps", math.inf)
            )
            > 5.0
            or float(
                acceptance.get("maximum_locobot_median_wheel_tracking_error_ratio", math.inf)
            )
            > 0.5
            or float(acceptance.get("stretch_motion_ratio", 0.0)) < 0.25
            or float(
                acceptance.get("minimum_stretch_wheel_side_contact_rate_over_1n", 0.0)
            )
            < 0.5
            or float(
                acceptance.get("maximum_stretch_wheel_measured_speed_abs_radps", math.inf)
            )
            > 5.0
            or float(
                acceptance.get("stretch_median_wheel_tracking_error_ratio", math.inf)
            )
            > 0.5
            or float(acceptance.get("maximum_stretch_abs_roll_pitch_rad", math.inf)) > 0.2
        ):
            raise SupportDiagnosticError(
                f"{task_label} acceptance thresholds are inconsistent"
            )
    return {
        "verified": True,
        "status": summary["status"],
        "diagnosis": summary["diagnosis"],
        "trace_rows": len(rows),
        "phase_counts": actual_counts,
        "articulation_count": summary["articulation_count"],
        "wheel_sensor_count": summary["wheel_sensor_count"],
        "all_body_sensor_count": summary["all_body_sensor_count"],
        "metadata_sha256": summary["metadata_sha256"],
        "trace_sha256": summary["trace_sha256"],
    }


def verify_audit(result_root: Path) -> dict[str, Any]:
    root = result_root.resolve(strict=True)
    audit_path = root / "diagnostic_audit.json"
    audit = _strict_load(audit_path)
    if audit.get("schema_version") != AUDIT_SCHEMA or audit.get("status") != "PASS":
        raise SupportDiagnosticError("diagnostic audit schema/status mismatch")
    if audit.get("automatic_diagnosis") != "UNRESOLVED":
        raise SupportDiagnosticError("diagnostic audit automatic-diagnosis identity mismatch")
    if audit.get("authoritative_diagnosis") != "LOCOBOT_NONDRIVE_SUPPORT_GEOMETRY":
        raise SupportDiagnosticError("diagnostic audit authoritative diagnosis mismatch")
    if audit.get("diagnosis_count") != 1 or audit.get("support_force_field") != "net_force_norm_n":
        raise SupportDiagnosticError("diagnostic audit force/diagnosis contract mismatch")
    expected_hashes = {
        "metadata_sha256": _hash_file(root / "metadata.json"),
        "trace_sha256": _hash_file(root / "support_contact_trace.jsonl"),
        "summary_sha256": _hash_file(root / "summary.json"),
    }
    for key, expected in expected_hashes.items():
        if audit.get("source", {}).get(key) != expected:
            raise SupportDiagnosticError(f"diagnostic audit {key} mismatch")
    if audit.get("decision", {}).get("fleet_physical_backend_qualified") is not False:
        raise SupportDiagnosticError("diagnostic audit must not qualify the fleet backend")
    return {
        "verified": True,
        "status": audit["status"],
        "automatic_diagnosis": audit["automatic_diagnosis"],
        "authoritative_diagnosis": audit["authoritative_diagnosis"],
        "support_force_field": audit["support_force_field"],
        "audit_sha256": _hash_file(audit_path),
        **expected_hashes,
    }


def audit_result(result_root: Path) -> dict[str, Any]:
    """Resolve the known GPU filter gap from the immutable isolated-scene net-force trace."""

    import numpy as np

    root = result_root.resolve(strict=True)
    verified = verify_result(root)
    metadata_path = root / "metadata.json"
    trace_path = root / "support_contact_trace.jsonl"
    summary_path = root / "summary.json"
    metadata = _strict_load(metadata_path)
    summary = _strict_load(summary_path)
    rows = _read_trace(trace_path)
    if summary.get("status") != "PARTIAL" or summary.get("diagnosis") != "UNRESOLVED":
        raise SupportDiagnosticError("audit requires the immutable PARTIAL/UNRESOLVED first result")
    expected_runtime = {
        "fresh_isaac_processes": 1,
        "vendor_worlds_loaded": 0,
        "production_drive_changes": 0,
        "root_pose_writes_after_reset": 0,
        "external_2d_vendor_environments": 0,
        "optimizer_steps": 0,
    }
    if metadata.get("runtime_counts") != expected_runtime:
        raise SupportDiagnosticError("isolated-scene runtime-count contract mismatch")
    if metadata.get("ground", {}).get("path") != GROUND_PATH:
        raise SupportDiagnosticError("isolated-scene ground identity mismatch")
    spawn_xy = [np.asarray(robot["spawn_xy"], dtype=np.float64) for robot in metadata["robots"]]
    minimum_spawn_separation = min(
        float(np.linalg.norm(spawn_xy[left] - spawn_xy[right]))
        for left in range(len(spawn_xy))
        for right in range(left + 1, len(spawn_xy))
    )
    if minimum_spawn_separation < 1.5:
        raise SupportDiagnosticError("robots were not isolated far enough for net-force attribution")
    ground_forces = np.asarray(
        [
            body["ground_force_norm_n"]
            for row in rows
            for robot in row["robots"]
            for body in robot["bodies"]
        ],
        dtype=np.float64,
    )
    net_forces = np.asarray(
        [
            body["net_force_norm_n"]
            for row in rows
            for robot in row["robots"]
            for body in robot["bodies"]
        ],
        dtype=np.float64,
    )
    if float(np.max(ground_forces)) > 1.0e-9 or float(np.max(net_forces)) <= 1.0:
        raise SupportDiagnosticError("persisted trace does not exhibit the expected filter/net gap")
    diagnosis, metrics = classify_support_contact(
        metadata, rows, support_force_field="net_force_norm_n"
    )
    if diagnosis != "LOCOBOT_NONDRIVE_SUPPORT_GEOMETRY":
        raise SupportDiagnosticError(f"net-force attribution remained unresolved: {diagnosis}")
    locobot_metrics = metrics["per_type"]["locobot"]
    locobot_top_bodies = [
        item["body_name"] for item in locobot_metrics["ranked_support_bodies"][:2]
    ]
    if set(locobot_top_bodies) != {
        "locobot_front_caster_link",
        "locobot_bump_caster_link",
    }:
        raise SupportDiagnosticError(
            f"LoCoBot top support bodies do not match caster attribution: {locobot_top_bodies}"
        )
    audit = {
        "schema_version": AUDIT_SCHEMA,
        "task_id": "TERRA-019A2C",
        "created_utc": _utc_now(),
        "status": "PASS",
        "automatic_diagnosis": summary["diagnosis"],
        "automatic_diagnosis_rejected": True,
        "authoritative_diagnosis": diagnosis,
        "diagnosis_count": 1,
        "support_force_field": "net_force_norm_n",
        "filter_gap": {
            "runtime_warning": (
                "GPU contact filter for collider '/World/TERRA019A2C/Ground' is not supported"
            ),
            "filtered_ground_force_max_n": float(np.max(ground_forces)),
            "net_contact_force_max_n": float(np.max(net_forces)),
            "resolution": (
                "Use per-body net contact force only for this isolated flat-ground scene; the "
                "filter-specific matrix is invalid on this GPU backend."
            ),
        },
        "scene_isolation": {
            "project_created_external_collision_objects": [GROUND_PATH],
            "vendor_worlds_loaded": 0,
            "self_collisions_enabled": False,
            "minimum_robot_spawn_separation_m": minimum_spawn_separation,
            "root_pose_writes_after_reset": 0,
        },
        "metrics": metrics,
        "decision": {
            "supported_next_repair_class": "LOCOBOT_CASTER_COLLISION_LOAD_PATH",
            "basis": (
                "All three LoCoBots had negligible translation while front and bump caster links "
                "carried continuous support and at least one driven-wheel side remained unloaded."
            ),
            "stretch_limit": (
                "Stretch retains a distinct zero-motion/poor-tracking signature despite bilateral "
                "wheel contact; this audit does not classify or repair it."
            ),
            "fleet_physical_backend_qualified": False,
        },
        "source": {
            "verification": verified,
            "metadata_sha256": _hash_file(metadata_path),
            "trace_sha256": _hash_file(trace_path),
            "summary_sha256": _hash_file(summary_path),
            "measurement_tool_sha256": (
                "1fb156854f83b7be3e2b359fd9b6ff7ee462a79d50fb3b07a4bf7cd5c1c60f59"
            ),
        },
    }
    _write_json_exclusive(root / "diagnostic_audit.json", audit)
    print(
        json.dumps(
            {
                "status": audit["status"],
                "automatic_diagnosis": audit["automatic_diagnosis"],
                "authoritative_diagnosis": diagnosis,
                "support_force_field": audit["support_force_field"],
            },
            sort_keys=True,
        )
    )
    return audit


def _plot(result_root: Path) -> int:
    import numpy as np
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    root = result_root.resolve(strict=True)
    verified = verify_result(root)
    metadata = _strict_load(root / "metadata.json")
    summary = _strict_load(root / "summary.json")
    audit_path = root / "diagnostic_audit.json"
    audit = _strict_load(audit_path) if audit_path.is_file() else None
    audit_verification = verify_audit(root) if audit is not None else None
    support_force_field = (
        audit["support_force_field"]
        if audit is not None
        else summary.get("metrics", {}).get("support_force_field", "ground_force_norm_n")
    )
    diagnosis = audit["authoritative_diagnosis"] if audit is not None else summary["diagnosis"]
    rows = _read_trace(root / "support_contact_trace.jsonl")
    figures = root / "figures"
    figures.mkdir(exist_ok=False)
    time_s = np.asarray([row["elapsed_s"] for row in rows], dtype=np.float64)
    outputs: list[tuple[str, Any]] = []
    fig, axes = plt.subplots(4, 1, figsize=(13, 13), sharex=True)
    for robot_index, axis in enumerate(axes):
        names = metadata["robots"][robot_index]["body_names"]
        series = {
            name: np.asarray(
                [
                    next(
                        body[support_force_field]
                        for body in row["robots"][robot_index]["bodies"]
                        if body["body_name"] == name
                    )
                    for row in rows
                ],
                dtype=np.float64,
            )
            for name in names
        }
        selected = sorted(names, key=lambda name: (-float(np.max(series[name])), name))[:6]
        for name in selected:
            axis.plot(time_s, series[name], label=name)
        axis.set_ylabel(f"R{robot_index} contact N")
        axis.grid(alpha=0.25)
        axis.legend(ncol=3, fontsize=7)
    axes[-1].set_xlabel("time (s)")
    fig.suptitle("Per-body net support contact on isolated project-owned flat ground")
    fig.tight_layout()
    outputs.append(("per_body_support_contact.png", fig))
    fig, axes = plt.subplots(4, 1, figsize=(13, 13), sharex=True)
    for robot_index, axis in enumerate(axes):
        positions = np.asarray(
            [row["robots"][robot_index]["root"]["position_xyz"][:2] for row in rows],
            dtype=np.float64,
        )
        displacement = np.linalg.norm(positions - positions[0], axis=1)
        wheel_forces = []
        for row in rows:
            robot = row["robots"][robot_index]
            wheel_names = set(robot["wheel_body_names"])
            wheel_forces.append(
                [
                    body[support_force_field]
                    for body in robot["bodies"]
                    if body["body_name"] in wheel_names
                ]
            )
        wheel_forces_array = np.asarray(wheel_forces, dtype=np.float64)
        axis.plot(time_s, displacement, color="black", label="root displacement m")
        force_axis = axis.twinx()
        force_axis.plot(time_s, wheel_forces_array[:, 0], label="left wheel contact N", alpha=0.7)
        force_axis.plot(time_s, wheel_forces_array[:, 1], label="right wheel contact N", alpha=0.7)
        axis.set_ylabel(f"R{robot_index} m")
        force_axis.set_ylabel("N")
        axis.grid(alpha=0.25)
        axis.legend(loc="upper left", fontsize=7)
        force_axis.legend(loc="upper right", fontsize=7)
    axes[-1].set_xlabel("time (s)")
    fig.suptitle("Driven-wheel net contact force versus physical root motion")
    fig.tight_layout()
    outputs.append(("wheel_traction_vs_root_motion.png", fig))
    manifest = {
        "schema_version": MANIFEST_SCHEMA,
        "source_metadata_sha256": _hash_file(root / "metadata.json"),
        "source_trace_sha256": _hash_file(root / "support_contact_trace.jsonl"),
        "source_summary_sha256": _hash_file(root / "summary.json"),
        "source_audit_sha256": _hash_file(audit_path) if audit_path.is_file() else None,
        "support_force_field": support_force_field,
        "diagnosis": diagnosis,
        "verification": verified,
        "audit_verification": audit_verification,
        "figures": [],
    }
    for name, figure in outputs:
        path = figures / name
        figure.savefig(path, dpi=140)
        plt.close(figure)
        manifest["figures"].append(
            {"path": f"figures/{name}", "bytes": path.stat().st_size, "sha256": _hash_file(path)}
        )
    _write_json_exclusive(figures / "figure_manifest.json", manifest)
    print(
        json.dumps(
            {
                "status": "PASS",
                "diagnosis": diagnosis,
                "figures": [item["path"] for item in manifest["figures"]],
            },
            sort_keys=True,
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "run":
        return _run(args)
    if args.command == "verify":
        result = verify_result(Path(args.result_root))
        if (Path(args.result_root) / "diagnostic_audit.json").is_file():
            result["audit"] = verify_audit(Path(args.result_root))
        print(json.dumps(result, sort_keys=True, allow_nan=False))
        return 0
    if args.command == "audit":
        audit_result(Path(args.result_root))
        return 0
    if args.command == "plot":
        return _plot(Path(args.result_root))
    raise SupportDiagnosticError(f"unsupported command {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
