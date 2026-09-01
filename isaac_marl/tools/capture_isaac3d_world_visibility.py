"""Capture one real Isaac GUI frame and certify the production visible-world composition."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback
from typing import Any


EXPECTED_TEXTURED_WORLD_SHA256 = (
    "ef53f468f57d9c5b2c95849d8f427921b2d01b3aa4c064469e9196eaa2b74bf0"
)
EXPECTED_COLLISION_WORLD_SHA256 = (
    "1e4d4003e3daa490ddc9db858454630da06dbc0d9b71fff3a19400d7785ddcad"
)
EXPECTED_WORLD_COLLISION_PRIMS = 221


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "repository-root", "world-usd", "textured-world-usd", "locobot-usd",
        "stretch-usd", "map-pgm", "map-yaml", "split-json",
        "asset-contract-json", "result-root",
    ):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--scenario-id", default="VA000")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    return parser


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _scenario(path: Path, scenario_id: str) -> tuple[tuple[float, float], ...]:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = list(data["training_scenarios"]) + list(data["validation_scenarios"])
    selected = [row for row in rows if row["scenario_id"] == scenario_id]
    if len(selected) != 1:
        raise RuntimeError(f"scenario {scenario_id!r} is not unique")
    return tuple(tuple(float(value) for value in xy) for xy in selected[0]["spawns"])


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repo / "isaac_marl").resolve(strict=True)))
    if args.device != "cuda:0":
        raise RuntimeError("world visibility capture requires cuda:0")
    if args.width < 1280 or args.height < 720:
        raise RuntimeError("world visibility evidence must be at least 1280x720")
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
    allowed_parent = (
        repo / "results" / "active_exploration" / "isaac3d_world_visibility"
    ).resolve(strict=False)
    if result_root.parent != allowed_parent or result_root.exists():
        raise RuntimeError(f"result root must be one new direct child of {allowed_parent}")
    if result_root == environment_root or environment_root in result_root.parents:
        raise RuntimeError("mutable visibility output must remain outside environment/**")
    spawns = _scenario(paths["split_json"], args.scenario_id)
    result_root.mkdir(parents=True, exist_ok=False)

    # GUI Kit must own NumPy initialization on this qualified Isaac Sim 5.1 capture path.
    from isaaclab.app import AppLauncher

    app_launcher = AppLauncher(
        headless=False, device=args.device, enable_cameras=True
    )
    simulation_app = app_launcher.app
    del simulation_app

    import numpy as np
    import omni.usd
    from PIL import Image
    from pxr import Usd, UsdGeom, UsdPhysics
    from isaac_marl.active3d.recording import IsaacOverheadRgbCamera, VideoSpec
    from isaac_marl.integrations.isaac3d_goal.asset_contract import (
        Isaac3DGoalConfig, load_asset_contract,
    )
    from isaac_marl.integrations.isaac3d_goal.physics_session import (
        Isaac3DPhysicsSession, SCENE_NAMESPACE,
    )

    summary: dict[str, Any]
    error = None
    try:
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
        session = Isaac3DPhysicsSession(config, bindings)
        session.setup()
        state = session.reset_episode(
            spawns_xy=spawns, headings_rad=(0.0,) * 4, settle_steps=20
        )
        sensors = session.read_sensors(frame_token=0)

        spec = VideoSpec(width=args.width, height=args.height)
        camera = IsaacOverheadRgbCamera(
            session.sim,
            app=app_launcher.app,
            scratch_root=result_root,
            spec=spec,
        )
        camera.finalize_after_initial_reset()
        frame = camera.capture()
        image_path = result_root / "world_overview.png"
        temporary_image = result_root / ".world_overview.tmp.png"
        Image.fromarray(frame).save(temporary_image, format="PNG")
        os.replace(temporary_image, image_path)

        stage = omni.usd.get_context().get_stage()
        world_root_path = f"{SCENE_NAMESPACE}/World"
        visual_root_path = f"{SCENE_NAMESPACE}/WorldVisuals"
        world_root = stage.GetPrimAtPath(world_root_path)
        visual_root = stage.GetPrimAtPath(visual_root_path)
        if not world_root.IsValid() or not visual_root.IsValid():
            raise RuntimeError(
                f"production world roots are invalid: {world_root_path}/{visual_root_path}"
            )
        collision_paths: list[str] = []
        active_collision_paths: list[str] = []
        visual_collision_paths: list[str] = []
        disabled_visual_collision_paths: list[str] = []
        visible_visual_collision_paths: list[str] = []
        wall_collision_paths: list[str] = []
        mesh_paths: list[str] = []
        for prim in Usd.PrimRange(world_root):
            path = str(prim.GetPath())
            if prim.HasAPI(UsdPhysics.CollisionAPI):
                collision_paths.append(path)
                enabled = UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr().Get()
                if enabled is not False:
                    active_collision_paths.append(path)
        for prim in Usd.PrimRange(visual_root):
            path = str(prim.GetPath())
            if prim.IsA(UsdGeom.Mesh):
                mesh_paths.append(path)
            if prim.HasAPI(UsdPhysics.CollisionAPI):
                visual_collision_paths.append(path)
                enabled = UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr().Get()
                if enabled is False:
                    disabled_visual_collision_paths.append(path)
                imageable = UsdGeom.Imageable(prim)
                if imageable and imageable.ComputeVisibility() != UsdGeom.Tokens.invisible:
                    visible_visual_collision_paths.append(path)
                if "wall" in path.lower():
                    wall_collision_paths.append(path)

        luminance = frame.astype(np.float64).mean(axis=2)
        horizontal_edges = np.abs(np.diff(luminance, axis=1)) > 12.0
        vertical_edges = np.abs(np.diff(luminance, axis=0)) > 12.0
        edge_density = float(
            (horizontal_edges.sum() + vertical_edges.sum())
            / (horizontal_edges.size + vertical_edges.size)
        )
        max_tilt = float(max(
            np.abs(state.root_roll_rad).max(), np.abs(state.root_pitch_rad).max()
        ))
        textured_sha = _sha256(paths["textured_world_usd"])
        collision_sha = _sha256(paths["world_usd"])
        checks = {
            "asset_contract_pass": asset_contract["status"] == "PASS",
            "production_collision_source_exact": (
                session.collision_world_source_usd == paths["world_usd"]
            ),
            "production_visual_source_exact": (
                session.visual_world_source_usd == paths["textured_world_usd"]
            ),
            "separate_physical_and_visual_roots": (
                session.world_spawn_record is not None
                and session.world_spawn_record["active_collision_world_instances"] == 1
                and session.world_spawn_record["collision_world_visible"] is False
                and session.world_spawn_record["visual_world_instances"] == 1
                and session.world_spawn_record["visual_layer_collision_enabled"] is False
            ),
            "collision_world_sha256_exact": (
                collision_sha == EXPECTED_COLLISION_WORLD_SHA256
            ),
            "textured_world_sha256_exact": (
                textured_sha == EXPECTED_TEXTURED_WORLD_SHA256
            ),
            "active_collision_prim_count_221": (
                len(collision_paths) == EXPECTED_WORLD_COLLISION_PRIMS
                and len(active_collision_paths) == EXPECTED_WORLD_COLLISION_PRIMS
            ),
            "visual_collision_prims_disabled_221": (
                len(visual_collision_paths) == EXPECTED_WORLD_COLLISION_PRIMS
                and len(disabled_visual_collision_paths) == EXPECTED_WORLD_COLLISION_PRIMS
            ),
            "visible_visual_geometry_221": (
                len(visible_visual_collision_paths) == EXPECTED_WORLD_COLLISION_PRIMS
            ),
            "wall_geometry_present": len(wall_collision_paths) > 0,
            "mesh_geometry_present": len(mesh_paths) > 0,
            "actual_isaac_rgb_nonblank": float(luminance.std()) > 10.0,
            "actual_isaac_rgb_has_edges": edge_density > 0.01,
            "raycaster_all_robots_have_hits": all(value > 0 for value in sensors.hit_counts),
            "planar_constraint_still_active": max_tilt <= 0.001,
            "finite_physical_state": all(np.isfinite(value).all() for value in (
                state.root_position_xyz, state.root_roll_rad, state.root_pitch_rad,
                state.root_yaw_rad, sensors.sector_scan,
            )),
        }
        summary = {
            "schema_version": "terra034-world-visibility-v1",
            "status": "PASS" if all(checks.values()) else "PARTIAL",
            "task_id": "TERRA-034",
            "scenario_id": args.scenario_id,
            "world_spawn_record": session.world_spawn_record,
            "collision_world_sha256": collision_sha,
            "textured_world_sha256": textured_sha,
            "counts": {
                "collision_prims": len(collision_paths),
                "active_collision_prims": len(active_collision_paths),
                "visual_collision_prims": len(visual_collision_paths),
                "disabled_visual_collision_prims": len(disabled_visual_collision_paths),
                "visible_visual_collision_prims": len(visible_visual_collision_paths),
                "wall_collision_prims": len(wall_collision_paths),
                "mesh_prims": len(mesh_paths),
                "physics_steps": session.physics_steps,
                "explicit_resets": session.episode_reset_count,
                "lidar_hits_per_robot": list(sensors.hit_counts),
            },
            "image": {
                "path": image_path.as_posix(),
                "sha256": _sha256(image_path),
                "bytes": image_path.stat().st_size,
                "shape": list(frame.shape),
                "luminance_std": float(luminance.std()),
                "edge_density": edge_density,
                "camera": camera.manifest(),
            },
            "metrics": {"max_abs_root_tilt_rad": max_tilt},
            "samples": {
                "wall_collision_paths": wall_collision_paths[:20],
                "visible_visual_collision_paths": visible_visual_collision_paths[:20],
            },
            "checks": checks,
            "error": None,
        }
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        summary = {
            "schema_version": "terra034-world-visibility-v1",
            "status": "PARTIAL",
            "task_id": "TERRA-034",
            "error": error,
            "traceback": traceback.format_exc(),
        }
    _write_json(result_root / "summary.json", summary)
    print(json.dumps({
        "status": summary["status"],
        "result_root": result_root.as_posix(),
        "counts": summary.get("counts"),
        "image": summary.get("image"),
        "checks": summary.get("checks"),
        "error": error,
    }, sort_keys=True, allow_nan=False), flush=True)
    sys.stdout.flush()
    os._exit(0 if summary["status"] == "PASS" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
