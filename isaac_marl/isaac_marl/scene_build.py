"""scene_build.py — shared scene spawning: the Deploy 3D world + the dimensionally-faithful fleet.

Import this ONLY after the Isaac app is launched (it imports ``isaaclab.sim``). Used by both
``scripts/screenshot_world.py`` (automated capture) and ``scripts/view_world.py`` (interactive
viewer) so the world/robot geometry lives in exactly one place.

The robots are stand-ins sized from the canonical Deploy spec (config.py via shared_spec):
LoCoBot x3 (compact round diff-drive, 360 deg lidar) and Stretch x1 (tall lift mast + arm, low
lidar). Swap in real interbotix/stretch USDs when available (see assets/README.md).
"""
from __future__ import annotations

import isaaclab.sim as sim_utils

from . import shared_spec as S
from .world_sdf import DEPLOY_WORLD_SDF, spawn_deploy_world


# --------------------------------------------------------------------------- world
def spawn_world(sdf_path: str | None = None, max_boxes: int = 0) -> int:
    """Procedural ground + lights + the Deploy 3D world. Returns the number of world boxes."""
    ground = sim_utils.CuboidCfg(
        size=(80.0, 80.0, 0.2),
        visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.22, 0.22, 0.26), roughness=0.95),
        collision_props=sim_utils.CollisionPropertiesCfg(),
    )
    ground.func("/World/ground", ground, translation=(0.0, 0.0, -0.1))
    sim_utils.DomeLightCfg(intensity=2000.0, color=(0.9, 0.9, 0.95)).func(
        "/World/DomeLight", sim_utils.DomeLightCfg(intensity=2000.0, color=(0.9, 0.9, 0.95))
    )
    sim_utils.DistantLightCfg(intensity=2500.0, angle=2.0).func(
        "/World/Sun", sim_utils.DistantLightCfg(intensity=2500.0, angle=2.0)
    )
    return spawn_deploy_world("/World/DeployWorld", sdf_path or DEPLOY_WORLD_SDF, max_boxes=max_boxes)


# --------------------------------------------------------------------------- primitives
def _cyl(root, name, x, y, z, r, h, color, axis="Z", emissive=(0.0, 0.0, 0.0)):
    cfg = sim_utils.CylinderCfg(
        radius=r, height=h, axis=axis,
        visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=color, emissive_color=emissive),
    )
    cfg.func(f"{root}/{name}", cfg, translation=(x, y, z))


def _box(root, name, x, y, z, size, color, emissive=(0.0, 0.0, 0.0)):
    cfg = sim_utils.CuboidCfg(
        size=size,
        visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=color, emissive_color=emissive),
        collision_props=sim_utils.CollisionPropertiesCfg(),
    )
    cfg.func(f"{root}/{name}", cfg, translation=(x, y, z))


def _wheels(root, x, y, half):
    for i, dy in enumerate((-half, half)):
        _cyl(root, f"wheel_{i}", x, y + dy, 0.05, 0.05, 0.035, (0.02, 0.02, 0.02), axis="Y")


# --------------------------------------------------------------------------- robots
def spawn_proxy_robot(root: str, x: float, y: float, robot_type: int) -> None:
    """Dimensionally-faithful stand-in for the Deploy fleet (real meshes are not in the repo)."""
    if robot_type == S.TYPE_STRETCH:
        _spawn_stretch(root, x, y)
    else:
        _spawn_locobot(root, x, y)


def _spawn_locobot(root: str, x: float, y: float) -> None:
    """Interbotix LoCoBot (Create3 base): compact round diff-drive, 360 deg lidar, small arm."""
    r = float(S.COSTMAP[S.TYPE_LOCOBOT]["inscribed"]) + 0.04   # ~0.17 m base radius
    _cyl(root, "base", x, y, 0.06, r, 0.10, (0.12, 0.38, 0.80))         # round mobile base
    _cyl(root, "deck", x, y, 0.13, r * 0.8, 0.04, (0.85, 0.85, 0.88))   # white deck
    _cyl(root, "tower", x, y, 0.30, 0.018, 0.34, (0.2, 0.2, 0.2))       # camera/arm tower
    _cyl(root, "lidar", x, y, 0.205, 0.05, 0.05, (0.05, 0.05, 0.05))    # 2D lidar puck
    _cyl(root, "cap", x, y, 0.52, 0.05, 0.06, (0.95, 0.12, 0.12), emissive=(0.5, 0.0, 0.0))  # top marker
    nose = sim_utils.SphereCfg(
        radius=0.035, visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.95, 0.85, 0.1)))
    nose.func(f"{root}/nose", nose, translation=(x + r, y, 0.12))
    _wheels(root, x, y, r * 0.9)


def _spawn_stretch(root: str, x: float, y: float) -> None:
    """Hello-Robot Stretch: narrow square base, tall lift mast + telescoping arm, low lidar."""
    bw = 2 * float(S.COSTMAP[S.TYPE_STRETCH]["inscribed"])      # ~0.35 m base
    teal = (0.0, 0.55, 0.55)
    _box(root, "base", x, y, 0.08, (bw, bw, 0.16), (0.88, 0.88, 0.90))  # square base
    _cyl(root, "lidar", x, y + bw * 0.4, 0.20, 0.05, 0.05, (0.05, 0.05, 0.05))  # forward low lidar
    mx, my = x - bw * 0.3, y - bw * 0.3
    _box(root, "mast", mx, my, 0.80, (0.07, 0.07, 1.40), (0.15, 0.15, 0.15))   # tall lift mast
    _box(root, "arm", x + 0.10, my, 1.30, (0.55, 0.05, 0.05), teal)            # telescoping arm
    _box(root, "gripper", x + 0.38, my, 1.30, (0.06, 0.10, 0.10), (0.1, 0.1, 0.1))
    _cyl(root, "cap", mx, my, 1.55, 0.05, 0.06, (0.10, 0.95, 0.30), emissive=(0.0, 0.5, 0.1))  # top marker
    _wheels(root, x, y, bw * 0.55)


def spawn_fleet(root_prefix: str = "/World/Robot") -> int:
    """Spawn the whole Deploy fleet (3 LoCoBot + 1 Stretch) at the canonical spawns. Returns count."""
    for i in range(len(S.AGENTS)):
        x, y = S.SPAWNS_WORLD[i]
        spawn_proxy_robot(f"{root_prefix}_{i}", x, y, S.agent_type(i))
    return len(S.AGENTS)


def spawn_usd_robot(root: str, x: float, y: float, which: str) -> bool:
    """Spawn a Nucleus robot USD (jetbot/carter). Returns False if the asset can't be loaded."""
    try:
        from isaaclab.utils.assets import ISAAC_NUCLEUS_DIR
        usd = {
            "jetbot": f"{ISAAC_NUCLEUS_DIR}/Robots/Jetbot/jetbot.usd",
            "carter": f"{ISAAC_NUCLEUS_DIR}/Robots/Carter/carter_v1.usd",
        }[which]
        cfg = sim_utils.UsdFileCfg(usd_path=usd)
        cfg.func(f"{root}/Robot", cfg, translation=(x, y, 0.1))
        return True
    except Exception:
        return False
