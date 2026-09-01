#!/usr/bin/env python3
"""Measure wheel-ground/base coupling in one fresh bounded Isaac process.

The module is import-safe without Isaac. The ``run`` subcommand launches Isaac once and writes a
strict, write-once diagnostic trace. The ``plot`` subcommand reads only that persisted evidence.
It never changes the production follower, actuator configuration, colliders, materials, or roots.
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


DIAGNOSES = (
    "FIXED_OR_KINEMATIC_ROOT",
    "NO_WHEEL_GROUND_CONTACT",
    "COLLISION_FILTER_OR_COLLIDER_FAILURE",
    "INSUFFICIENT_DRIVE_EFFORT_OR_FORCE_LIMIT",
    "WRONG_JOINT_AXIS_OR_SIGN",
    "WRONG_WHEEL_RADIUS_OR_SCALE",
    "EXCESSIVE_SLIP_OR_FRICTION_FAILURE",
    "UNRESOLVED",
)
PHASES = (
    ("zero", 0.0, 0.0),
    ("low_speed_straight", 0.05, 0.0),
    ("medium_speed_straight", 0.15, 0.0),
    ("reverse", -0.10, 0.0),
    ("in_place_turn", 0.0, 0.50),
)
TICKS_PER_PHASE = 30
TRACE_SCHEMA = "terra-019a2-drive-coupling-trace-v1"
SUMMARY_SCHEMA = "terra-019a2-drive-coupling-summary-v1"


class DiagnosticError(RuntimeError):
    """Raised when a diagnostic contract cannot be satisfied."""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    for name in (
        "repository_root", "world_usd", "textured_world_usd", "locobot_usd", "stretch_usd",
        "split_json", "asset_contract_json", "result_root",
    ):
        run.add_argument("--" + name.replace("_", "-"), required=True)
    run.add_argument("--device", required=True)
    run.add_argument("--headless", action="store_true", required=True)
    run.add_argument("--scenario-id", default="TR000")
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


def _write_json_exclusive(path: Path, value: Any) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(_jsonable(value), handle, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False)
        handle.write("\n")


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
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _strict_load(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle, parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)))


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
        for path in (repository_root / "environment").rglob("*") if path.is_file()
    }
    mismatch = []
    total_bytes = 0
    for relative, path in current.items():
        total_bytes += path.stat().st_size
        if relative in expected and _hash_file(path) != expected[relative]:
            mismatch.append(relative)
    result = {
        "snapshot_sha256": _hash_file(snapshot),
        "snapshot_records": len(records),
        "vendor_files": len(current),
        "vendor_bytes": total_bytes,
        "malformed": len(malformed),
        "duplicate": len(records) - len(expected),
        "missing": len(set(expected) - set(current)),
        "extra": len(set(current) - set(expected)),
        "mismatch": len(mismatch),
    }
    result["exact"] = (
        result["snapshot_records"] == 207 and result["vendor_files"] == 207
        and result["vendor_bytes"] == 190884990
        and result["snapshot_sha256"] == "7707ed4264ff6bdc705c0d08d5247641139ed9f80a2f7fde889dca60194d4277"
        and not any(result[key] for key in ("malformed", "duplicate", "missing", "extra", "mismatch"))
    )
    return result


def _load_spawns(path: Path, scenario_id: str) -> tuple[tuple[float, float], ...]:
    data = _strict_load(path)
    if data.get("split_id") != "POHANG-SPAWN-TRAIN-VAL-V2":
        raise DiagnosticError("split is not POHANG-SPAWN-TRAIN-VAL-V2")
    matches = [item for item in data["training_scenarios"] if item["scenario_id"] == scenario_id]
    if len(matches) != 1 or scenario_id != "TR000":
        raise DiagnosticError("diagnostic requires exactly training scenario TR000")
    if matches[0].get("scenario_sha256") != "0d9f59eaf78afb972443f6b2cc41dd93da8b838bd434e9f81a26020a6a3da056":
        raise DiagnosticError("TR000 fingerprint mismatch")
    return tuple((float(x), float(y)) for x, y in matches[0]["spawns"])


def wheel_targets(body_v_mps: float, body_w_radps: float, radius_m: float, base_m: float) -> tuple[float, float]:
    if radius_m <= 0.0 or base_m <= 0.0:
        raise DiagnosticError("wheel radius and base must be positive")
    return (
        (body_v_mps - 0.5 * body_w_radps * base_m) / radius_m,
        (body_v_mps + 0.5 * body_w_radps * base_m) / radius_m,
    )


def body_from_wheels(left_radps: float, right_radps: float, radius_m: float, base_m: float) -> tuple[float, float]:
    return (
        0.5 * radius_m * (left_radps + right_radps),
        radius_m * (right_radps - left_radps) / base_m,
    )


def integrate_unicycle(pose: Iterable[float], v_mps: float, w_radps: float, dt: float) -> list[float]:
    x, y, yaw = (float(value) for value in pose)
    mid = yaw + 0.5 * w_radps * dt
    return [x + v_mps * math.cos(mid) * dt, y + v_mps * math.sin(mid) * dt, yaw + w_radps * dt]


def _quat_rotate_wxyz(quaternion: Iterable[float], vector: Iterable[float]) -> list[float]:
    import numpy as np
    w, x, y, z = (float(value) for value in quaternion)
    qvec = np.asarray([x, y, z], dtype=np.float64)
    vec = np.asarray(list(vector), dtype=np.float64)
    rotated = vec + 2.0 * np.cross(qvec, np.cross(qvec, vec) + w * vec)
    return rotated.tolist()


def _np(value: Any):
    import numpy as np
    if hasattr(value, "detach"):
        return value.detach().cpu().numpy()
    if hasattr(value, "numpy"):
        return value.numpy()
    return np.asarray(value)


def _runtime_relative(spawn_root: str, default_prim: str, source_prim: str) -> str:
    if not source_prim.startswith(default_prim):
        raise DiagnosticError(f"prim {source_prim} is not below default prim {default_prim}")
    return spawn_root.rstrip("/") + source_prim[len(default_prim):]


def _material_record(prim: Any, UsdPhysics: Any, PhysxSchema: Any, UsdShade: Any) -> dict[str, Any]:
    try:
        material, relationship = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
        del relationship
        if not material or not material.GetPrim().IsValid():
            return {"path": None, "static_friction": None, "dynamic_friction": None,
                    "friction_combine_mode": None, "reason": "no bound physics material"}
        mat_prim = material.GetPrim()
        physics = UsdPhysics.MaterialAPI(mat_prim)
        physx = PhysxSchema.PhysxMaterialAPI(mat_prim)
        def get(attribute):
            return None if not attribute else attribute.Get()
        return {
            "path": str(mat_prim.GetPath()),
            "static_friction": get(physics.GetStaticFrictionAttr()),
            "dynamic_friction": get(physics.GetDynamicFrictionAttr()),
            "restitution": get(physics.GetRestitutionAttr()),
            "friction_combine_mode": get(physx.GetFrictionCombineModeAttr()),
            "restitution_combine_mode": get(physx.GetRestitutionCombineModeAttr()),
            "reason": None,
        }
    except Exception as exc:
        return {"path": None, "static_friction": None, "dynamic_friction": None,
                "friction_combine_mode": None, "reason": f"material query failed: {type(exc).__name__}: {exc}"}


def _collider_record(stage: Any, path: str, UsdPhysics: Any, PhysxSchema: Any, UsdShade: Any) -> dict[str, Any]:
    prim = stage.GetPrimAtPath(path)
    if not prim.IsValid():
        return {"path": path, "valid": False, "collision_enabled": None, "material": None,
                "filtered_pairs": [], "applied_schemas": [], "reason": "prim absent"}
    collision = UsdPhysics.CollisionAPI(prim)
    enabled = collision.GetCollisionEnabledAttr().Get() if collision else None
    filtered = []
    try:
        if prim.HasAPI(UsdPhysics.FilteredPairsAPI):
            filtered = [str(target) for target in UsdPhysics.FilteredPairsAPI(prim).GetFilteredPairsRel().GetTargets()]
    except Exception:
        filtered = []
    return {
        "path": path,
        "valid": True,
        "collision_api": bool(collision),
        "collision_enabled": True if enabled is None and collision else enabled,
        "material": _material_record(prim, UsdPhysics, PhysxSchema, UsdShade),
        "filtered_pairs": filtered,
        "applied_schemas": list(prim.GetAppliedSchemas()),
        "reason": None,
    }


def _joint_axis_record(stage: Any, joint_path: str, robot: Any, UsdPhysics: Any, Gf: Any) -> dict[str, Any]:
    prim = stage.GetPrimAtPath(joint_path)
    joint = UsdPhysics.RevoluteJoint(prim)
    token = str(joint.GetAxisAttr().Get()) if joint else ""
    basis = {"X": [1.0, 0.0, 0.0], "Y": [0.0, 1.0, 0.0], "Z": [0.0, 0.0, 1.0]}.get(token)
    if basis is None:
        return {"joint_path": joint_path, "axis_token": token, "axis_body0_local": None,
                "body0_path": None, "body0_index": None, "reason": "unsupported/absent joint axis"}
    body0_targets = joint.GetBody0Rel().GetTargets()
    body0_path = str(body0_targets[0]) if body0_targets else None
    local_rot = joint.GetLocalRot0Attr().Get()
    axis = Gf.Rotation(local_rot).TransformDir(Gf.Vec3d(*basis))
    body0_name = body0_path.rsplit("/", 1)[-1] if body0_path else None
    body0_ids = robot.find_bodies([body0_name], preserve_order=True)[0] if body0_name else []
    return {
        "joint_path": joint_path,
        "axis_token": token,
        "axis_body0_local": [float(axis[0]), float(axis[1]), float(axis[2])],
        "body0_path": body0_path,
        "body0_name": body0_name,
        "body0_index": int(body0_ids[0]) if len(body0_ids) == 1 else None,
        "reason": None if len(body0_ids) == 1 else "body0 could not be mapped to one runtime body",
    }


def _wheel_body_source_paths(robot_asset: dict[str, Any]) -> dict[str, str]:
    result = {}
    for side in ("left", "right"):
        matches = [path for path in robot_asset["collision_prim_paths"] if side in path.lower() and "wheel" in path.lower()]
        if len(matches) != 1:
            raise DiagnosticError(f"expected one {side} wheel collision path; got {matches}")
        result[side] = matches[0].split("/collisions/", 1)[0]
    return result


def _wheel_joint_source_paths(robot_asset: dict[str, Any]) -> dict[str, str]:
    result = {}
    names = robot_asset["wheel_joint_names"]
    for side in ("left", "right"):
        matches = [record["path"] for record in robot_asset["joint_records"] if record["name"] == names[side]]
        if len(matches) != 1:
            raise DiagnosticError(f"expected one {side} wheel joint record; got {matches}")
        result[side] = matches[0]
    return result


def _wheel_radius_estimate(stage: Any, collider_paths: list[str], UsdGeom: Any, Usd: Any) -> dict[str, Any]:
    import numpy as np
    try:
        cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render, UsdGeom.Tokens.proxy])
        ranges = [cache.ComputeWorldBound(stage.GetPrimAtPath(path)).ComputeAlignedBox() for path in collider_paths]
        lows = np.asarray([[r.GetMin()[i] for i in range(3)] for r in ranges], dtype=np.float64)
        highs = np.asarray([[r.GetMax()[i] for i in range(3)] for r in ranges], dtype=np.float64)
        size = np.max(highs, axis=0) - np.min(lows, axis=0)
        radius = float(sorted(size.tolist())[-2] * 0.5)
        return {"world_aabb_size_m": size.tolist(), "estimated_radius_m": radius, "reason": None}
    except Exception as exc:
        return {"world_aabb_size_m": None, "estimated_radius_m": None,
                "reason": f"bbox query failed: {type(exc).__name__}: {exc}"}


def _build_static(session: Any, asset: dict[str, Any], bindings: dict[str, Any]) -> tuple[dict[str, Any], Any]:
    import omni.usd
    from isaacsim.core.simulation_manager import SimulationManager
    from pxr import Gf, PhysxSchema, Usd, UsdGeom, UsdPhysics, UsdShade

    stage = omni.usd.get_context().get_stage()
    world_asset = asset["worlds"]["collision"]
    world_colliders = [
        _runtime_relative(f"{session.robot_spawn_roots[0].split('/Robots/', 1)[0]}/World", world_asset["default_prim"], path)
        for path in world_asset["collision_prim_paths"]
    ]
    sim_view = SimulationManager.get_physics_sim_view()
    contact_error = None
    try:
        contact_view = sim_view.create_rigid_contact_view(
            "/World/Task019/Robots/robot_*/*wheel",
            filter_patterns=world_colliders,
            max_contact_data_count=8192,
        )
        if not contact_view.check():
            raise DiagnosticError("wheel contact view check returned false")
    except Exception as exc:
        contact_view = None
        contact_error = f"{type(exc).__name__}: {exc}"

    robots = []
    wheel_by_path: dict[str, tuple[int, str]] = {}
    for robot_index, robot in enumerate(session.robots):
        key = "locobot" if robot_index < 3 else "stretch"
        source = asset["robots"][key]
        binding = bindings[key]
        body_sources = _wheel_body_source_paths(source)
        joint_sources = _wheel_joint_source_paths(source)
        ids = session.wheel_joint_ids[robot_index]
        masses = _np(robot.root_physx_view.get_masses())[0]
        inertias = _np(robot.root_physx_view.get_inertias())[0]
        root_path = _runtime_relative(session.robot_spawn_roots[robot_index], source["default_prim"], source["articulation_root_prim"])
        base_path = _runtime_relative(session.robot_spawn_roots[robot_index], source["default_prim"], source["root_base_body_prim"])
        root_prim = stage.GetPrimAtPath(root_path)
        base_prim = stage.GetPrimAtPath(base_path)
        kinematic_values = []
        for prim in (root_prim, base_prim):
            if prim.IsValid() and prim.HasAPI(UsdPhysics.RigidBodyAPI):
                value = UsdPhysics.RigidBodyAPI(prim).GetKinematicEnabledAttr().Get()
                if value is not None:
                    kinematic_values.append(bool(value))
        wheels = {}
        for side_index, side in enumerate(("left", "right")):
            body_path = _runtime_relative(session.robot_spawn_roots[robot_index], source["default_prim"], body_sources[side])
            collision_sources = [path for path in source["collision_prim_paths"] if path.startswith(body_sources[side] + "/")]
            collision_paths = [_runtime_relative(session.robot_spawn_roots[robot_index], source["default_prim"], path) for path in collision_sources]
            body_name = body_sources[side].rsplit("/", 1)[-1]
            body_ids = robot.find_bodies([body_name], preserve_order=True)[0]
            if len(body_ids) != 1:
                raise DiagnosticError(f"robot {robot_index} {side} wheel body resolution failed: {body_ids}")
            body_id = int(body_ids[0])
            joint_path = _runtime_relative(session.robot_spawn_roots[robot_index], source["default_prim"], joint_sources[side])
            axis = _joint_axis_record(stage, joint_path, robot, UsdPhysics, Gf)
            wheel = {
                "side": side, "joint_id": int(ids[side_index]), "joint_name": session.wheel_joint_names[robot_index][side_index],
                "joint_path": joint_path, "body_id": body_id, "body_name": body_name,
                "body_path": body_path, "collision_paths": collision_paths,
                "colliders": [_collider_record(stage, path, UsdPhysics, PhysxSchema, UsdShade) for path in collision_paths],
                "axis": axis, "mass_kg": float(masses[body_id]), "inertia": _jsonable(inertias[body_id]),
                "geometry": _wheel_radius_estimate(stage, collision_paths, UsdGeom, Usd),
            }
            wheels[side] = wheel
            wheel_by_path[body_path] = (robot_index, side)
        actuator = robot.actuators["wheels"]
        robot_record = {
            "robot_index": robot_index, "robot_type": key, "spawn_root": session.robot_spawn_roots[robot_index],
            "root": {"articulation_root_path": root_path, "base_body_path": base_path,
                     "fixed_base": bool(robot.is_fixed_base), "kinematic_enabled": any(kinematic_values),
                     "dynamic": not bool(robot.is_fixed_base) and not any(kinematic_values)},
            "robot_total_mass_kg": float(masses.sum()), "body_names": list(robot.body_names),
            "drive": {"type": type(actuator).__name__, "implicit": bool(actuator.is_implicit_model),
                      "stiffness": _jsonable(_np(actuator.stiffness)), "damping": _jsonable(_np(actuator.damping)),
                      "effort_limit": _jsonable(_np(actuator.effort_limit)),
                      "effort_limit_sim": _jsonable(_np(actuator.effort_limit_sim)),
                      "velocity_limit": _jsonable(_np(actuator.velocity_limit)),
                      "velocity_limit_sim": _jsonable(_np(actuator.velocity_limit_sim))},
            "configured_wheel_radius_m": float(session.config.wheel_radii[robot_index]),
            "configured_wheel_base_m": float(session.config.wheel_bases[robot_index]),
            "wheels": wheels,
        }
        robots.append(robot_record)
    metadata = {
        "schema_version": TRACE_SCHEMA, "created_utc": _utc_now(), "host": socket.gethostname(),
        "physics_dt_s": session.config.physics_dt, "control_decimation": session.config.control_decimation,
        "control_dt_s": session.config.physics_dt * session.config.control_decimation,
        "ticks_per_phase": TICKS_PER_PHASE, "phases": [{"name": name, "body_v_mps": v, "body_w_radps": w} for name, v, w in PHASES],
        "robots": robots,
        "contact_view": {"valid": contact_view is not None,
                         "error": contact_error,
                         "sensor_paths": [] if contact_view is None else list(contact_view.sensor_paths),
                         "filter_paths": [] if contact_view is None else list(contact_view.filter_paths),
                         "sensor_count": 0 if contact_view is None else int(contact_view.sensor_count),
                         "filter_count": 0 if contact_view is None else int(contact_view.filter_count),
                         "max_contact_data_count": 0 if contact_view is None else int(contact_view.max_contact_data_count)},
        "world_colliders": [_collider_record(stage, path, UsdPhysics, PhysxSchema, UsdShade) for path in world_colliders],
        "wheel_path_mapping": {path: [robot, side] for path, (robot, side) in wheel_by_path.items()},
        "production_behavior_changes": 0, "root_pose_writes_after_reset": 0,
    }
    return metadata, contact_view


def _contact_records(contact_view: Any, metadata: dict[str, Any], dt: float) -> dict[tuple[int, str], dict[str, Any]]:
    import numpy as np
    defaults = {
        (robot, side): {"net_force_w": None, "net_force_norm_n": None, "contact_count": None,
                        "points_w": None, "normals_w": None, "normal_force_n": None,
                        "friction_force_w": None, "ground_collider_paths": None, "reason": metadata["contact_view"]["error"]}
        for robot in range(4) for side in ("left", "right")
    }
    if contact_view is None:
        return defaults
    sensor_paths = list(contact_view.sensor_paths); filter_paths = list(contact_view.filter_paths)
    mapping = metadata["wheel_path_mapping"]
    try:
        net = _np(contact_view.get_net_contact_forces(dt=dt)).reshape(contact_view.sensor_count, 3)
        force, points, normals, separation, counts, starts = contact_view.get_contact_data(dt=dt)
        friction, friction_points, friction_counts, friction_starts = contact_view.get_friction_data(dt=dt)
        del separation, friction_points
        force = _np(force).reshape(-1); points = _np(points).reshape(-1, 3); normals = _np(normals).reshape(-1, 3)
        counts = _np(counts).reshape(contact_view.sensor_count, contact_view.filter_count)
        starts = _np(starts).reshape(contact_view.sensor_count, contact_view.filter_count)
        friction = _np(friction).reshape(-1, 3)
        friction_counts = _np(friction_counts).reshape(contact_view.sensor_count, contact_view.filter_count)
        friction_starts = _np(friction_starts).reshape(contact_view.sensor_count, contact_view.filter_count)
        for sensor_index, sensor_path in enumerate(sensor_paths):
            if sensor_path not in mapping:
                continue
            key = tuple(mapping[sensor_path])
            point_rows=[]; normal_rows=[]; scalar_rows=[]; ground=[]; friction_sum=np.zeros(3, dtype=np.float64)
            for filter_index, ground_path in enumerate(filter_paths):
                count=int(counts[sensor_index, filter_index]); start=int(starts[sensor_index, filter_index])
                if count:
                    point_rows.extend(points[start:start+count].tolist()); normal_rows.extend(normals[start:start+count].tolist()); scalar_rows.extend(force[start:start+count].tolist()); ground.append(ground_path)
                fcount=int(friction_counts[sensor_index, filter_index]); fstart=int(friction_starts[sensor_index, filter_index])
                if fcount: friction_sum += friction[fstart:fstart+fcount].sum(axis=0)
            defaults[key] = {"net_force_w": net[sensor_index].tolist(), "net_force_norm_n": float(np.linalg.norm(net[sensor_index])),
                             "contact_count": len(point_rows), "points_w": point_rows, "normals_w": normal_rows,
                             "normal_force_n": scalar_rows, "friction_force_w": friction_sum.tolist(),
                             "ground_collider_paths": ground, "reason": None}
    except Exception as exc:
        reason=f"contact read failed: {type(exc).__name__}: {exc}"
        for value in defaults.values(): value["reason"] = reason
    return defaults


def _tick_record(session: Any, metadata: dict[str, Any], contact_view: Any, phase_name: str,
                 phase_tick: int, global_tick: int, commands: list[Any], expected_command: list[list[float]],
                 expected_measured: list[list[float]]) -> dict[str, Any]:
    import numpy as np
    state = session.state(); contacts = _contact_records(contact_view, metadata, session.config.physics_dt)
    control_dt = metadata["control_dt_s"]
    robots=[]
    for robot_index, robot in enumerate(session.robots):
        static = metadata["robots"][robot_index]; ids=list(session.wheel_joint_ids[robot_index])
        measured=_np(robot.data.joint_vel)[0,ids].astype(np.float64); positions=_np(robot.data.joint_pos)[0,ids].astype(np.float64)
        actuation=_np(robot.root_physx_view.get_dof_actuation_forces())[0,ids].astype(np.float64)
        projected=_np(robot.root_physx_view.get_dof_projected_joint_forces())[0,ids].astype(np.float64)
        cmd=commands[robot_index]
        v_measured,w_measured=body_from_wheels(measured[0],measured[1],static["configured_wheel_radius_m"],static["configured_wheel_base_m"])
        expected_command[robot_index]=integrate_unicycle(expected_command[robot_index],cmd.body_v_mps,cmd.body_w_radps,control_dt)
        expected_measured[robot_index]=integrate_unicycle(expected_measured[robot_index],v_measured,w_measured,control_dt)
        root_quat=_np(robot.data.root_quat_w)[0].astype(np.float64)
        forward=np.asarray(_quat_rotate_wxyz(root_quat,[1.0,0.0,0.0]),dtype=np.float64)
        root_forward=float(np.dot(state.root_linear_velocity_xyz[robot_index],forward))
        wheel_rows=[]
        for side_index,side in enumerate(("left","right")):
            wheel_static=static["wheels"][side]; body_id=wheel_static["body_id"]
            body_pos=_np(robot.data.body_pos_w)[0,body_id].astype(np.float64)
            axis_meta=wheel_static["axis"]; body0_index=axis_meta["body0_index"]
            if body0_index is None or axis_meta["axis_body0_local"] is None:
                axis_world=None
            else:
                body0_quat=_np(robot.data.body_quat_w)[0,body0_index].astype(np.float64)
                axis_world=_quat_rotate_wxyz(body0_quat,axis_meta["axis_body0_local"])
            contact=contacts[(robot_index,side)]
            surface_forward=None; slip=None; slip_ratio=None
            if axis_world is not None and contact["points_w"]:
                tangential=[]
                omega=np.asarray(axis_world,dtype=np.float64)*measured[side_index]
                for point in contact["points_w"]:
                    tangential.append(np.cross(omega,np.asarray(point,dtype=np.float64)-body_pos))
                surface_forward=float(np.mean([np.dot(value,forward) for value in tangential]))
                slip=surface_forward-root_forward
                slip_ratio=abs(slip)/max(abs(surface_forward),0.02)
            wheel_rows.append({"side":side,"joint_id":ids[side_index],"command_radps":[cmd.left_wheel_radps,cmd.right_wheel_radps][side_index],
                               "measured_radps":float(measured[side_index]),"position_rad":float(positions[side_index]),
                               "actuation_effort_nm":float(actuation[side_index]),"projected_joint_effort_nm":float(projected[side_index]),
                               "world_rotation_axis":axis_world,"body_center_w":body_pos.tolist(),"contact":contact,
                               "surface_speed_forward_mps":surface_forward,"root_speed_forward_mps":root_forward,
                               "tangential_slip_mps":slip,"slip_ratio":slip_ratio,
                               "static":wheel_static})
        robots.append({"robot_index":robot_index,"robot_type":static["robot_type"],
                       "command_body_v_mps":cmd.body_v_mps,"command_body_w_radps":cmd.body_w_radps,
                       "measured_wheel_body_v_mps":v_measured,"measured_wheel_body_w_radps":w_measured,
                       "root_pose":{"position_xyz":state.root_position_xyz[robot_index].tolist(),"yaw_rad":float(state.root_yaw_rad[robot_index])},
                       "root_twist":{"linear_xyz":state.root_linear_velocity_xyz[robot_index].tolist(),"angular_xyz":state.root_angular_velocity_xyz[robot_index].tolist()},
                       "expected_pose_from_command":expected_command[robot_index],"expected_pose_from_measured_wheels":expected_measured[robot_index],
                       "base_contact_force_norm_n":float(state.contact_force_norm[robot_index]),
                       "static":{"root":static["root"],"robot_total_mass_kg":static["robot_total_mass_kg"],"drive":static["drive"],
                                 "configured_wheel_radius_m":static["configured_wheel_radius_m"],"configured_wheel_base_m":static["configured_wheel_base_m"]},
                       "wheels":wheel_rows})
    return {"schema_version":TRACE_SCHEMA,"global_tick":global_tick,"phase":phase_name,"phase_tick":phase_tick,
            "physics_steps":session.physics_steps,"elapsed_s":global_tick*control_dt,"robots":robots}


def classify_diagnosis(metadata: dict[str, Any], rows: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    import numpy as np
    roots=[robot["root"] for robot in metadata.get("robots",[])]
    fixed_or_kinematic=any(root.get("fixed_base") or root.get("kinematic_enabled") for root in roots)
    wheel_colliders=[collider for robot in metadata.get("robots",[]) for wheel in robot["wheels"].values() for collider in wheel["colliders"]]
    collider_failure=(not metadata.get("contact_view",{}).get("valid",False) or not wheel_colliders
                      or any(not collider.get("valid") or collider.get("collision_enabled") is False for collider in wheel_colliders))
    nonzero=[]; straight=[]
    for row in rows:
        for robot in row["robots"]:
            for wheel in robot["wheels"]:
                if abs(float(wheel["command_radps"]))>1e-6: nonzero.append(wheel)
                if row["phase"] in ("low_speed_straight","medium_speed_straight","reverse"): straight.append(wheel)
    contact_values=[wheel["contact"]["net_force_norm_n"] for wheel in nonzero if wheel["contact"]["net_force_norm_n"] is not None]
    contact_rate=float(np.mean(np.asarray(contact_values)>1.0)) if contact_values else 0.0
    tracking=[abs(wheel["measured_radps"]-wheel["command_radps"])/max(abs(wheel["command_radps"]),0.1) for wheel in nonzero]
    tracking_error=float(np.median(tracking)) if tracking else math.inf
    efforts=[]
    for row in rows:
        for robot,static in zip(row["robots"],metadata.get("robots",[])):
            limit_values=np.asarray(static["drive"]["effort_limit_sim"],dtype=np.float64).reshape(-1)
            limit=float(np.max(np.abs(limit_values))) if limit_values.size else math.inf
            for wheel in robot["wheels"]:
                if math.isfinite(limit) and limit>0: efforts.append(abs(wheel["actuation_effort_nm"])/limit)
    effort_utilization=float(max(efforts)) if efforts else 0.0
    opposite=[]; slips=[]
    for row in rows:
        if row["phase"] not in ("low_speed_straight","medium_speed_straight","reverse"): continue
        for robot in row["robots"]:
            values=[wheel["surface_speed_forward_mps"] for wheel in robot["wheels"]]
            if all(value is not None and abs(value)>0.005 for value in values): opposite.append(values[0]*values[1]<0.0)
            slips.extend([wheel["slip_ratio"] for wheel in robot["wheels"] if wheel["slip_ratio"] is not None])
    opposite_rate=float(np.mean(opposite)) if opposite else 0.0
    median_slip=float(np.median(slips)) if slips else 0.0
    radius_errors=[]
    for robot in metadata.get("robots",[]):
        configured=robot["configured_wheel_radius_m"]
        for wheel in robot["wheels"].values():
            estimated=wheel["geometry"]["estimated_radius_m"]
            if estimated is not None: radius_errors.append(abs(estimated-configured)/configured)
    max_radius_error=float(max(radius_errors)) if radius_errors else 0.0
    path_actual=0.0; path_expected=0.0
    previous={}
    for row in rows:
        for robot in row["robots"]:
            idx=robot["robot_index"]; xy=np.asarray(robot["root_pose"]["position_xyz"][:2],dtype=np.float64)
            if idx in previous: path_actual += float(np.linalg.norm(xy-previous[idx]))
            previous[idx]=xy
            path_expected += abs(float(robot["command_body_v_mps"]))*metadata["control_dt_s"]
    root_motion_ratio=path_actual/max(path_expected,1e-9)
    metrics={"fixed_or_kinematic":fixed_or_kinematic,"collider_failure":collider_failure,"contact_rate_over_1n":contact_rate,
             "median_velocity_tracking_error_ratio":tracking_error,"max_effort_limit_utilization":effort_utilization,
             "opposite_surface_direction_rate":opposite_rate,"median_slip_ratio":median_slip,
             "max_wheel_radius_relative_error":max_radius_error,"actual_to_commanded_path_ratio":root_motion_ratio,
             "thresholds":{"contact_rate":0.10,"tracking_error":0.50,"effort_utilization":0.90,"opposite_rate":0.50,
                           "radius_error":0.25,"slip_ratio":0.75,"root_motion_ratio":0.25}}
    if fixed_or_kinematic: diagnosis="FIXED_OR_KINEMATIC_ROOT"
    elif collider_failure: diagnosis="COLLISION_FILTER_OR_COLLIDER_FAILURE"
    elif contact_rate<0.10: diagnosis="NO_WHEEL_GROUND_CONTACT"
    elif tracking_error>0.50 and effort_utilization>=0.90: diagnosis="INSUFFICIENT_DRIVE_EFFORT_OR_FORCE_LIMIT"
    elif opposite_rate>=0.50: diagnosis="WRONG_JOINT_AXIS_OR_SIGN"
    elif max_radius_error>0.25: diagnosis="WRONG_WHEEL_RADIUS_OR_SCALE"
    elif tracking_error<=0.50 and root_motion_ratio<0.25 and median_slip>0.75: diagnosis="EXCESSIVE_SLIP_OR_FRICTION_FAILURE"
    else: diagnosis="UNRESOLVED"
    return diagnosis,metrics


def _read_trace(path: Path) -> list[dict[str, Any]]:
    rows=[]
    with path.open("r",encoding="utf-8") as handle:
        for line_number,line in enumerate(handle,1):
            if not line.endswith("\n"): raise DiagnosticError(f"trace line {line_number} lacks newline")
            rows.append(json.loads(line,parse_constant=lambda token:(_ for _ in()).throw(ValueError(token))))
    return rows


def _run(args: argparse.Namespace) -> int:
    repository_root=Path(args.repository_root).resolve(strict=True); package_root=(repository_root/"isaac_marl").resolve(strict=True)
    sys.path.insert(0,str(package_root))
    if args.device!="cuda:0" or not args.headless: raise DiagnosticError("diagnostic requires cuda:0 and --headless")
    paths={name:Path(getattr(args,name)).resolve(strict=True) for name in ("world_usd","textured_world_usd","locobot_usd","stretch_usd","split_json","asset_contract_json")}
    result_root=Path(args.result_root).resolve(strict=False); environment_root=(repository_root/"environment").resolve(strict=True)
    if environment_root==result_root or environment_root in result_root.parents: raise DiagnosticError("result root resolves under vendor tree")
    if result_root.exists(): raise DiagnosticError(f"result root exists: {result_root}")
    vendor_pre=_vendor_integrity(repository_root)
    if not vendor_pre["exact"]: raise DiagnosticError(f"vendor preflight failed: {vendor_pre}")
    spawns=_load_spawns(paths["split_json"],args.scenario_id)
    result_root.mkdir(parents=True,exist_ok=False); trace_path=result_root/"drive_trace.jsonl"
    trace_handle=trace_path.open("x",encoding="utf-8",newline="\n")
    app=None; session=None; metadata=None; rows=[]; error=None
    try:
        from isaaclab.app import AppLauncher
        app=AppLauncher(headless=True,device=args.device).app
        from isaac_marl.integrations.isaac3d_goal.asset_contract import Isaac3DGoalConfig,load_asset_contract
        from isaac_marl.integrations.isaac3d_goal.goal_follower import NavigationStatus,WheelCommand
        from isaac_marl.integrations.isaac3d_goal.physics_session import Isaac3DPhysicsSession
        config=Isaac3DGoalConfig(repository_root=repository_root,environment_root=environment_root,
            world_usd=paths["world_usd"],textured_world_usd=paths["textured_world_usd"],locobot_usd=paths["locobot_usd"],stretch_usd=paths["stretch_usd"],
            map_pgm=(repository_root/"environment/rrt_marl/map_pohang_open.pgm").resolve(strict=True),map_yaml=(repository_root/"environment/rrt_marl/map_pohang_open.yaml").resolve(strict=True),
            asset_contract_json=paths["asset_contract_json"],result_root=result_root,spawns_xy=spawns,headings_rad=(0.0,0.0,0.0,0.0))
        asset,bindings=load_asset_contract(config.asset_contract_json); session=Isaac3DPhysicsSession(config,bindings); session.setup()
        metadata,contact_view=_build_static(session,asset,bindings); metadata.update({"task_id":"TERRA-019A2","scenario_id":args.scenario_id,
            "device":args.device,"headless":True,"vendor_pre":vendor_pre,"production_physics_session_sha256":_hash_file(repository_root/"isaac_marl/isaac_marl/integrations/isaac3d_goal/physics_session.py")})
        _write_json_exclusive(result_root/"metadata.json",metadata)
        initial=session.state(); expected_command=[[float(initial.root_position_xyz[i,0]),float(initial.root_position_xyz[i,1]),float(initial.root_yaw_rad[i])] for i in range(4)]
        expected_measured=[list(value) for value in expected_command]; global_tick=0
        for phase_name,body_v,body_w in PHASES:
            for phase_tick in range(TICKS_PER_PHASE):
                commands=[]
                for robot_index in range(4):
                    left,right=wheel_targets(body_v,body_w,config.wheel_radii[robot_index],config.wheel_bases[robot_index])
                    commands.append(WheelCommand(robot_index=robot_index,status=NavigationStatus.ACTIVE,body_v_mps=body_v,body_w_radps=body_w,
                        left_wheel_radps=left,right_wheel_radps=right,joint_ids=session.wheel_joint_ids[robot_index],goal_distance_m=None))
                session.step_commands(commands); global_tick+=1
                row=_tick_record(session,metadata,contact_view,phase_name,phase_tick,global_tick,commands,expected_command,expected_measured)
                trace_handle.write(json.dumps(_jsonable(row),ensure_ascii=True,sort_keys=True,allow_nan=False)+"\n"); trace_handle.flush(); rows.append(row)
    except Exception as exc:
        error=f"{type(exc).__name__}: {exc}"
        traceback_text=traceback.format_exc()
    else:
        traceback_text=None
    finally:
        trace_handle.close()
    vendor_post=_vendor_integrity(repository_root)
    if not vendor_post["exact"]: error=error or "vendor postflight failed"
    if metadata is None:
        diagnosis="UNRESOLVED"; metrics={}
    else:
        diagnosis,metrics=classify_diagnosis(metadata,rows)
    phases_seen=sorted(set(row["phase"] for row in rows)); expected_phases=sorted(name for name,_,_ in PHASES)
    complete=(error is None and len(rows)==len(PHASES)*TICKS_PER_PHASE and phases_seen==expected_phases and diagnosis!="UNRESOLVED" and vendor_post["exact"])
    summary={"schema_version":SUMMARY_SCHEMA,"task_id":"TERRA-019A2","status":"PASS" if complete else "PARTIAL","diagnosis":diagnosis,
             "diagnosis_count":1,"allowed_diagnosis":diagnosis in DIAGNOSES,"metrics":metrics,"trace_rows":len(rows),"phases_seen":phases_seen,
             "physics_steps":0 if session is None else session.physics_steps,"articulation_count":0 if session is None else session.articulation_count,
             "wheel_joint_count":0 if session is None else sum(len(ids) for ids in session.wheel_joint_ids),"error":error,"traceback":traceback_text,
             "vendor_pre":vendor_pre,"vendor_post":vendor_post,"runtime_counts":{"fresh_isaac_processes":1,"production_drive_changes":0,
             "root_pose_writes_after_reset":0,"external_2d_vendor_environments":0,"optimizer_steps":0},"created_utc":_utc_now()}
    _write_json_exclusive(result_root/"summary.json",summary)
    print(json.dumps({"status":summary["status"],"diagnosis":diagnosis,"trace_rows":len(rows),"physics_steps":summary["physics_steps"],"result_root":result_root.as_posix(),"error":error},sort_keys=True,allow_nan=False),flush=True)
    sys.stdout.flush(); os._exit(0 if complete else 2)


def _plot(args: argparse.Namespace) -> int:
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    root=Path(args.result_root).resolve(strict=True); metadata=_strict_load(root/"metadata.json"); summary=_strict_load(root/"summary.json"); rows=_read_trace(root/"drive_trace.jsonl")
    figures=root/"figures"; figures.mkdir(exist_ok=False)
    t=np.asarray([row["elapsed_s"] for row in rows],dtype=np.float64)
    phase=[row["phase"] for row in rows]
    def arrays(robot,side):
        idx=0 if side=="left" else 1
        wheel=[row["robots"][robot]["wheels"][idx] for row in rows]
        return (np.asarray([w["command_radps"] for w in wheel]),np.asarray([w["measured_radps"] for w in wheel]),
                np.asarray([w["contact"]["net_force_norm_n"] or 0.0 for w in wheel]),np.asarray([w["slip_ratio"] or 0.0 for w in wheel]),
                np.asarray([w["actuation_effort_nm"] for w in wheel]))
    outputs=[]
    fig,axes=plt.subplots(4,1,figsize=(12,12),sharex=True)
    for r,ax in enumerate(axes):
        for side,style in (("left","-"),("right","--")):
            cmd,meas,_,_,_=arrays(r,side); ax.plot(t,cmd,style,label=f"{side} command"); ax.plot(t,meas,style,alpha=.55,label=f"{side} measured")
        ax.set_ylabel(f"R{r} rad/s"); ax.grid(alpha=.25); ax.legend(ncol=4,fontsize=7)
    axes[-1].set_xlabel("time (s)"); fig.suptitle("Wheel command versus measured velocity"); fig.tight_layout(); outputs.append(("wheel_command_vs_measured.png",fig))
    fig,axes=plt.subplots(4,1,figsize=(12,12),sharex=True)
    for r,ax in enumerate(axes):
        actual=np.asarray([row["robots"][r]["root_pose"]["position_xyz"][:2] for row in rows]); expected=np.asarray([row["robots"][r]["expected_pose_from_command"][:2] for row in rows]); measured=np.asarray([row["robots"][r]["expected_pose_from_measured_wheels"][:2] for row in rows]); origin=actual[0]
        ax.plot(t,np.linalg.norm(actual-origin,axis=1),label="measured root"); ax.plot(t,np.linalg.norm(expected-origin,axis=1),label="command odometry"); ax.plot(t,np.linalg.norm(measured-origin,axis=1),label="wheel odometry")
        ax.set_ylabel(f"R{r} m"); ax.grid(alpha=.25); ax.legend(fontsize=8)
    axes[-1].set_xlabel("time (s)"); fig.suptitle("Expected versus measured base motion"); fig.tight_layout(); outputs.append(("expected_vs_measured_base_motion.png",fig))
    fig,axes=plt.subplots(4,1,figsize=(12,12),sharex=True)
    for r,ax in enumerate(axes):
        for side in ("left","right"):
            _,_,force,slip,_=arrays(r,side); ax.plot(t,force,label=f"{side} force N"); ax.plot(t,slip,label=f"{side} slip ratio",alpha=.7)
        ax.set_ylabel(f"R{r}"); ax.grid(alpha=.25); ax.legend(ncol=4,fontsize=7)
    axes[-1].set_xlabel("time (s)"); fig.suptitle("Wheel contact force and tangential slip"); fig.tight_layout(); outputs.append(("contact_force_and_slip.png",fig))
    fig,axes=plt.subplots(4,1,figsize=(12,12),sharex=True)
    for r,ax in enumerate(axes):
        for side in ("left","right"):
            _,meas,_,_,effort=arrays(r,side); ax.plot(t,meas,label=f"{side} rad/s"); ax.plot(t,effort,label=f"{side} effort Nm",alpha=.7)
        ax.set_ylabel(f"R{r}"); ax.grid(alpha=.25); ax.legend(ncol=4,fontsize=7)
    axes[-1].set_xlabel("time (s)"); fig.suptitle("Joint effort and velocity"); fig.tight_layout(); outputs.append(("joint_effort_and_velocity.png",fig))
    manifest={"schema_version":"terra-019a2-figure-manifest-v1","source_trace":"drive_trace.jsonl","source_trace_sha256":_hash_file(root/"drive_trace.jsonl"),
              "source_metadata_sha256":_hash_file(root/"metadata.json"),"source_summary_sha256":_hash_file(root/"summary.json"),"diagnosis":summary["diagnosis"],"figures":[]}
    for name,fig in outputs:
        path=figures/name
        if path.exists(): raise DiagnosticError(f"refusing figure overwrite: {path}")
        fig.savefig(path,dpi=140); plt.close(fig); manifest["figures"].append({"path":f"figures/{name}","bytes":path.stat().st_size,"sha256":_hash_file(path)})
    _write_json_exclusive(figures/"figure_manifest.json",manifest)
    print(json.dumps({"status":"PASS","figures":[item["path"] for item in manifest["figures"]],"diagnosis":summary["diagnosis"]},sort_keys=True)); return 0


def main(argv: list[str] | None = None) -> int:
    args=_parser().parse_args(argv)
    if args.command=="run": return _run(args)
    if args.command=="plot": return _plot(args)
    raise DiagnosticError(f"unsupported command {args.command}")


if __name__=="__main__":
    raise SystemExit(main())
