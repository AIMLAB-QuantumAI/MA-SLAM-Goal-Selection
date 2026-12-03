"""Inspect TASK-019 vendor USD assets in one fresh headless Isaac process.

This tool is intentionally standalone and performs no simulation rollout. It opens the immutable
vendor USDs read-only after :class:`isaaclab.app.AppLauncher` starts, records the composed USD
contract, verifies the minimum articulation/wheel/base requirements, and writes project-owned JSON
and Markdown evidence outside ``environment/**``.

Every input and output path is required explicitly. The current working directory and environment
variables never select an asset.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from typing import Any


SCHEMA_VERSION = "task019-isaac3d-asset-contract-v1"
ROBOT_KEYS = ("locobot", "stretch")


class AssetInspectionError(RuntimeError):
    """Raised when the inspection contract cannot be produced safely."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolved_file(value: str, *, name: str) -> Path:
    path = Path(value).expanduser().resolve(strict=True)
    if not path.is_file():
        raise AssetInspectionError(f"{name} must resolve to a regular file: {path}")
    return path


def _resolved_output(
    value: str,
    *,
    repository_root: Path,
    environment_root: Path,
    replace_existing: bool,
) -> Path:
    path = Path(value).expanduser().resolve(strict=False)
    try:
        path.relative_to(environment_root)
    except ValueError:
        pass
    else:
        raise AssetInspectionError(f"output must not resolve under environment/**: {path}")
    try:
        path.relative_to(repository_root)
    except ValueError as exc:
        raise AssetInspectionError(f"output must resolve under the repository root: {path}") from exc
    if path.exists() and not replace_existing:
        raise AssetInspectionError(f"refusing to overwrite existing output: {path}")
    return path


def _repo_path(path: Path, repository_root: Path) -> str:
    return path.relative_to(repository_root).as_posix()


def _asset_identity(path: Path, repository_root: Path) -> dict[str, Any]:
    return {
        "path": _repo_path(path, repository_root),
        "resolved_path": path.as_posix(),
        "byte_size": path.stat().st_size,
        "sha256": _sha256(path),
    }


def _stage_dependencies(path: Path, stage: Any, repository_root: Path) -> dict[str, Any]:
    from pxr import Sdf, UsdUtils

    unresolved: list[str] = []
    dependency_error = None
    try:
        _layers, _assets, unresolved_paths = UsdUtils.ComputeAllDependencies(
            Sdf.AssetPath(str(path))
        )
        unresolved = sorted(str(item) for item in unresolved_paths)
    except Exception as exc:  # preserve evidence rather than guessing
        dependency_error = f"{type(exc).__name__}: {exc}"

    used_layers = []
    for layer in stage.GetUsedLayers():
        identifier = str(layer.realPath or layer.identifier)
        layer_path = Path(identifier).resolve(strict=False) if identifier else None
        record: dict[str, Any] = {"identifier": identifier}
        if layer_path is not None and layer_path.is_file():
            record.update(
                {
                    "path": (
                        _repo_path(layer_path, repository_root)
                        if repository_root in layer_path.parents
                        else layer_path.as_posix()
                    ),
                    "byte_size": layer_path.stat().st_size,
                    "sha256": _sha256(layer_path),
                }
            )
        else:
            record["missing"] = True
        used_layers.append(record)

    unresolved_payloads = []
    payload_prims = []
    for prim in stage.TraverseAll():
        if prim.HasPayload():
            item = {"prim_path": str(prim.GetPath()), "loaded": bool(prim.IsLoaded())}
            payload_prims.append(item)
            if not item["loaded"]:
                unresolved_payloads.append(item["prim_path"])
    return {
        "used_layers": sorted(used_layers, key=lambda item: item["identifier"]),
        "missing_references": unresolved,
        "unresolved_payloads": sorted(unresolved_payloads),
        "payload_prims": sorted(payload_prims, key=lambda item: item["prim_path"]),
        "dependency_query_error": dependency_error,
    }


def _joint_type(prim: Any) -> str | None:
    type_name = str(prim.GetTypeName())
    if not (type_name.startswith("Physics") and type_name.endswith("Joint")):
        return None
    return type_name.removeprefix("Physics").removesuffix("Joint").lower()


def _wheel_joint_names(joints: list[dict[str, Any]]) -> tuple[str | None, str | None]:
    resolved: dict[str, str] = {}
    for side in ("left", "right"):
        matches = [
            joint["name"]
            for joint in joints
            if joint["joint_type"] == "revolute"
            and "wheel" in joint["name"].lower()
            and side in joint["name"].lower()
            and not any(token in joint["name"].lower() for token in ("caster", "drop"))
        ]
        if len(matches) == 1:
            resolved[side] = matches[0]
    return resolved.get("left"), resolved.get("right")


def _inspect_stage(path: Path, repository_root: Path, *, robot: bool) -> dict[str, Any]:
    from pxr import Usd, UsdGeom, UsdPhysics

    stage = Usd.Stage.Open(str(path), load=Usd.Stage.LoadAll)
    if stage is None:
        raise AssetInspectionError(f"Usd.Stage.Open returned None: {path}")
    default_prim = stage.GetDefaultPrim()
    prims = list(stage.Traverse(Usd.TraverseInstanceProxies(Usd.PrimAllPrimsPredicate)))
    collisions = [
        str(prim.GetPath()) for prim in prims if prim.HasAPI(UsdPhysics.CollisionAPI)
    ]
    drive_prims = []
    for prim in prims:
        schemas = [str(value) for value in prim.GetAppliedSchemas()]
        properties = [str(value) for value in prim.GetPropertyNames()]
        if any("DriveAPI" in value for value in schemas) or any(
            value.startswith("drive:") for value in properties
        ):
            drive_prims.append(str(prim.GetPath()))

    result: dict[str, Any] = {
        **_asset_identity(path, repository_root),
        "default_prim": str(default_prim.GetPath()) if default_prim else None,
        "up_axis": str(UsdGeom.GetStageUpAxis(stage)),
        "meters_per_unit": float(UsdGeom.GetStageMetersPerUnit(stage)),
        "collision_api_present": bool(collisions),
        "collision_prim_count": len(collisions),
        "collision_prim_paths": sorted(collisions),
        "drive_api_present": bool(drive_prims),
        "drive_prim_count": len(drive_prims),
        "drive_prim_paths": sorted(drive_prims),
        **_stage_dependencies(path, stage, repository_root),
    }
    if not robot:
        return result

    articulation_roots = [
        str(prim.GetPath())
        for prim in prims
        if prim.HasAPI(UsdPhysics.ArticulationRootAPI)
    ]
    rigid_bodies = [
        {"name": prim.GetName(), "path": str(prim.GetPath())}
        for prim in prims
        if prim.HasAPI(UsdPhysics.RigidBodyAPI)
    ]
    joints = []
    for prim in prims:
        kind = _joint_type(prim)
        if kind is not None:
            joints.append(
                {
                    "usd_joint_index": len(joints),
                    "name": prim.GetName(),
                    "path": str(prim.GetPath()),
                    "joint_type": kind,
                    "drive_api_present": str(prim.GetPath()) in drive_prims,
                }
            )
    movable = [joint for joint in joints if joint["joint_type"] in ("revolute", "prismatic")]
    for index, joint in enumerate(movable):
        joint["movable_joint_index"] = index

    left_wheel, right_wheel = _wheel_joint_names(joints)
    joint_index = {joint["name"]: joint["movable_joint_index"] for joint in movable}

    base_candidates = [
        body
        for body in rigid_bodies
        if body["name"].lower().endswith("base_link")
        or body["name"].lower().endswith("base_footprint")
    ]
    base_candidates.sort(
        key=lambda item: (
            0 if item["name"].lower().endswith("base_link") else 1,
            len(item["path"]),
            item["path"],
        )
    )
    base = base_candidates[0] if base_candidates else None

    lidar_candidates = []
    for prim in prims:
        name = prim.GetName().lower()
        path_key = str(prim.GetPath()).lower()
        if ("lidar" in name or "laser" in name or "sensor" in name) and not any(
            token in path_key for token in ("/visuals/", "/collisions/")
        ):
            lidar_candidates.append(
                {
                    "name": prim.GetName(),
                    "path": str(prim.GetPath()),
                    "type_name": str(prim.GetTypeName()),
                }
            )

    result.update(
        {
            "articulation_root_prims": sorted(articulation_roots),
            "articulation_root_prim": articulation_roots[0] if len(articulation_roots) == 1 else None,
            "rigid_body_prims": sorted(rigid_bodies, key=lambda item: item["path"]),
            "rigid_body_prim_paths": sorted(item["path"] for item in rigid_bodies),
            "joint_records": joints,
            "joint_names": [joint["name"] for joint in joints],
            "joint_types": [joint["joint_type"] for joint in joints],
            "movable_joint_names": [joint["name"] for joint in movable],
            "wheel_joint_names": {"left": left_wheel, "right": right_wheel},
            "wheel_joint_indices": {
                "left": joint_index.get(left_wheel),
                "right": joint_index.get(right_wheel),
            },
            "root_base_body_name": base["name"] if base else None,
            "root_base_body_prim": base["path"] if base else None,
            "base_body_candidates": base_candidates,
            "lidar_sensor_link_candidates": sorted(
                lidar_candidates, key=lambda item: item["path"]
            ),
        }
    )
    requirements = {
        "one_articulation_root": len(articulation_roots) == 1,
        "two_independent_wheel_joints": (
            left_wheel is not None
            and right_wheel is not None
            and left_wheel != right_wheel
            and joint_index.get(left_wheel) is not None
            and joint_index.get(right_wheel) is not None
        ),
        "usable_root_base_body": base is not None,
        "no_missing_references": not result["missing_references"],
        "no_unresolved_payloads": not result["unresolved_payloads"],
        "collision_api_present": result["collision_api_present"],
        "drive_api_present": result["drive_api_present"],
    }
    result["requirements"] = requirements
    # The task's fail-closed asset gate is intentionally mechanical. Missing material resolver
    # dependencies (for example OmniPBR.mdl) and absent collision APIs remain recorded evidence,
    # but they are qualified later by the real physical smoke rather than being silently promoted
    # into an articulation/wheel/base precondition.
    result["minimum_contract_valid"] = all(
        requirements[key]
        for key in (
            "one_articulation_root",
            "two_independent_wheel_joints",
            "usable_root_base_body",
        )
    )
    return result


def _write_json(path: Path, payload: dict[str, Any], *, replace_existing: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "w" if replace_existing else "x"
    with path.open(mode, encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _write_markdown(path: Path, payload: dict[str, Any], *, replace_existing: bool) -> None:
    lines = [
        "# TASK-019 Isaac 3D Vendor Asset Contract",
        "",
        f"- Status: `{payload['status']}`",
        f"- Schema: `{payload['schema_version']}`",
        f"- Isaac Sim launched: `{payload['runtime']['isaac_sim_launched']}`",
        f"- PhysX interface available: `{payload['runtime']['physx_interface_available']}`",
        f"- CUDA device: `{payload['runtime']['cuda_device_name']}`",
        "",
        "## Referenced assets",
        "",
        "| Role | Path | Bytes | SHA-256 |",
        "|---|---|---:|---|",
    ]
    for role, asset in payload["assets"].items():
        lines.append(
            f"| {role} | `{asset['path']}` | {asset['byte_size']} | `{asset['sha256']}` |"
        )
    for key in ROBOT_KEYS:
        robot = payload["robots"][key]
        lines.extend(
            [
                "",
                f"## {key}",
                "",
                f"- Default prim: `{robot['default_prim']}`",
                f"- Up axis / metres per unit: `{robot['up_axis']}` / `{robot['meters_per_unit']}`",
                f"- Articulation root: `{robot['articulation_root_prim']}`",
                f"- Base body: `{robot['root_base_body_name']}` (`{robot['root_base_body_prim']}`)",
                f"- Wheel joints: `{robot['wheel_joint_names']}`",
                f"- Wheel indices: `{robot['wheel_joint_indices']}`",
                f"- Rigid bodies / joints: `{len(robot['rigid_body_prims'])}` / `{len(robot['joint_records'])}`",
                f"- LiDAR/sensor candidates: `{[item['path'] for item in robot['lidar_sensor_link_candidates']]}`",
                f"- Missing references: `{robot['missing_references']}`",
                f"- Unresolved payloads: `{robot['unresolved_payloads']}`",
                f"- Collision API / drive API: `{robot['collision_api_present']}` / `{robot['drive_api_present']}`",
                f"- Minimum contract valid: `{robot['minimum_contract_valid']}`",
            ]
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "This is runtime-observed read-only USD composition evidence. Joint indices are the stable",
            "indices in the composed movable-joint inventory recorded by this inspection; the physical",
            "session must still verify that Isaac Lab resolves the same names before commanding them.",
            "",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "w" if replace_existing else "x"
    with path.open(mode, encoding="utf-8", newline="\n") as stream:
        stream.write("\n".join(lines))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True)
    parser.add_argument("--world-usd", required=True)
    parser.add_argument("--textured-world-usd", required=True)
    parser.add_argument("--locobot-usd", required=True)
    parser.add_argument("--stretch-usd", required=True)
    parser.add_argument("--output-json", required=True)
    parser.add_argument("--output-md", required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument(
        "--replace-existing",
        action="store_true",
        help="replace only the explicitly supplied project-owned audit outputs",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repository_root = Path(args.repository_root).expanduser().resolve(strict=True)
    environment_root = (repository_root / "environment").resolve(strict=True)
    assets = {
        "world_collision": _resolved_file(args.world_usd, name="world-usd"),
        "world_textured": _resolved_file(args.textured_world_usd, name="textured-world-usd"),
        "locobot": _resolved_file(args.locobot_usd, name="locobot-usd"),
        "stretch": _resolved_file(args.stretch_usd, name="stretch-usd"),
    }
    for role, path in assets.items():
        try:
            path.relative_to(environment_root)
        except ValueError as exc:
            raise AssetInspectionError(f"{role} must resolve under immutable environment/**: {path}") from exc
    output_json = _resolved_output(
        args.output_json,
        repository_root=repository_root,
        environment_root=environment_root,
        replace_existing=args.replace_existing,
    )
    output_md = _resolved_output(
        args.output_md,
        repository_root=repository_root,
        environment_root=environment_root,
        replace_existing=args.replace_existing,
    )
    if args.device != "cuda:0":
        raise AssetInspectionError(f"TASK-019 requires --device cuda:0; got {args.device!r}")

    from isaaclab.app import AppLauncher

    app = AppLauncher(headless=True, device=args.device).app
    import torch

    physx_available = False
    physx_error = None
    try:
        import omni.physx

        physx_available = omni.physx.get_physx_interface() is not None
    except Exception as exc:
        physx_error = f"{type(exc).__name__}: {exc}"

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "task_id": "TASK-019",
        "experiment_id": "EXP-005",
        "runtime": {
            "python_executable": sys.executable,
            "isaac_sim_launched": bool(app is not None),
            "physx_interface_available": physx_available,
            "physx_error": physx_error,
            "torch_version": torch.__version__,
            "cuda_available": bool(torch.cuda.is_available()),
            "cuda_device": args.device,
            "cuda_device_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        },
        "assets": {key: _asset_identity(path, repository_root) for key, path in assets.items()},
        "worlds": {
            "collision": _inspect_stage(assets["world_collision"], repository_root, robot=False),
            "textured": _inspect_stage(assets["world_textured"], repository_root, robot=False),
        },
        "robots": {
            key: _inspect_stage(assets[key], repository_root, robot=True) for key in ROBOT_KEYS
        },
    }
    runtime_valid = (
        payload["runtime"]["isaac_sim_launched"]
        and payload["runtime"]["physx_interface_available"]
        and payload["runtime"]["cuda_available"]
    )
    worlds_valid = all(
        not world["missing_references"]
        and not world["unresolved_payloads"]
        and world["collision_api_present"]
        and math.isfinite(world["meters_per_unit"])
        for world in payload["worlds"].values()
    )
    robots_valid = all(payload["robots"][key]["minimum_contract_valid"] for key in ROBOT_KEYS)
    payload["checks"] = {
        "runtime_valid": runtime_valid,
        "worlds_valid": worlds_valid,
        "robots_valid": robots_valid,
    }
    payload["status"] = "PASS" if runtime_valid and worlds_valid and robots_valid else "BLOCKED"

    _write_json(output_json, payload, replace_existing=args.replace_existing)
    _write_markdown(output_md, payload, replace_existing=args.replace_existing)
    print(
        json.dumps(
            {
                "status": payload["status"],
                "json": output_json.as_posix(),
                "markdown": output_md.as_posix(),
                "checks": payload["checks"],
                "wheel_joint_names": {
                    key: payload["robots"][key]["wheel_joint_names"] for key in ROBOT_KEYS
                },
                "wheel_joint_indices": {
                    key: payload["robots"][key]["wheel_joint_indices"] for key in ROBOT_KEYS
                },
            },
            sort_keys=True,
            allow_nan=False,
        ),
        flush=True,
    )
    sys.stdout.flush()
    code = 0 if payload["status"] == "PASS" else 2
    os._exit(code)


if __name__ == "__main__":
    raise SystemExit(main())
