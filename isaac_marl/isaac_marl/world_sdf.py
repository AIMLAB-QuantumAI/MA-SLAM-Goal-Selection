"""world_sdf.py — reconstruct the Deploy Gazebo world (``tesla_world_ketg_4``) as 3D Isaac geometry.

The Deploy simulation world ships as an SDF (``deploy/tesla_assets/worlds/tesla_world_ketg_4``).
Its static collision geometry is ~98% inline ``<box>`` primitives (517 boxes, 82 models, only a few
decorative meshes, no external includes). This module:

  1. parses every ``<box>`` collision, composing the ``model -> link -> collision`` poses into a
     single world-frame transform, and
  2. spawns each box as a **3D static collider** in Isaac Lab.

Result: the real Deploy world (walls, floor panels, columns, doors) exists in full 3D inside Isaac
Lab, so robots, physics, ray-cast LiDAR, and the camera all see the genuine Gazebo layout.

``parse_boxes`` is **stdlib-only** (importable without Isaac, e.g. for unit checks).
``spawn_deploy_world`` requires ``isaaclab``.
"""
from __future__ import annotations

import math
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

_HERE = Path(__file__).resolve()
# isaac_marl/isaac_marl/world_sdf.py -> repo root = parents[2]
_REPO = _HERE.parents[2]
DEPLOY_WORLD_SDF = Path(
    os.environ.get("DEPLOY_WORLD_SDF", _REPO / "deploy" / "tesla_assets" / "worlds" / "tesla_world_ketg_4")
)

Vec3 = tuple[float, float, float]
Mat3 = list[list[float]]


@dataclass
class BoxPrim:
    """A world-frame 3D box collider extracted from the SDF."""

    center: Vec3                      # world position of the box center (m)
    quat_wxyz: tuple[float, float, float, float]  # world orientation
    size: Vec3                        # full extents (m)
    model: str
    link: str


# --------------------------------------------------------------------------- 3D math (no numpy)
_IDENTITY: tuple[Mat3, list[float]] = ([[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]], [0.0, 0.0, 0.0])


def _euler_to_R(r: float, p: float, y: float) -> Mat3:
    """SDF roll-pitch-yaw (about X, Y, Z) -> rotation matrix R = Rz(y) Ry(p) Rx(r)."""
    cr, sr = math.cos(r), math.sin(r)
    cp, sp = math.cos(p), math.sin(p)
    cy, sy = math.cos(y), math.sin(y)
    return [
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp, cp * sr, cp * cr],
    ]


def _matmul(a: Mat3, b: Mat3) -> Mat3:
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def _matvec(a: Mat3, v: list[float]) -> list[float]:
    return [sum(a[i][k] * v[k] for k in range(3)) for i in range(3)]


def _compose(parent: tuple[Mat3, list[float]], child: tuple[Mat3, list[float]]) -> tuple[Mat3, list[float]]:
    """Compose two (R, t) transforms: world = parent ∘ child."""
    pr, pt = parent
    cr, ct = child
    return _matmul(pr, cr), [a + b for a, b in zip(_matvec(pr, ct), pt)]


def _R_to_quat(m: Mat3) -> tuple[float, float, float, float]:
    """Rotation matrix -> quaternion (w, x, y, z)."""
    m00, m01, m02 = m[0]
    m10, m11, m12 = m[1]
    m20, m21, m22 = m[2]
    tr = m00 + m11 + m22
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        w, x, y, z = 0.25 * s, (m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        w, x, y, z = (m21 - m12) / s, 0.25 * s, (m01 + m10) / s, (m02 + m20) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        w, x, y, z = (m02 - m20) / s, (m01 + m10) / s, 0.25 * s, (m12 + m21) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2
        w, x, y, z = (m10 - m01) / s, (m02 + m20) / s, (m12 + m21) / s, 0.25 * s
    return (w, x, y, z)


def _pose_of(elem: ET.Element | None) -> tuple[Mat3, list[float]]:
    if elem is None:
        return _IDENTITY
    pose = elem.find("pose")
    if pose is None or not (pose.text and pose.text.strip()):
        return _IDENTITY
    vals = [float(v) for v in pose.text.split()]
    vals = (vals + [0.0] * 6)[:6]
    x, y, z, r, p, yaw = vals
    return (_euler_to_R(r, p, yaw), [x, y, z])


def _walk_model(model: ET.Element, parent: tuple[Mat3, list[float]], out: list[BoxPrim]) -> None:
    model_T = _compose(parent, _pose_of(model))
    mname = model.get("name", "model")
    for link in model.findall("link"):
        link_T = _compose(model_T, _pose_of(link))
        lname = link.get("name", "link")
        for col in link.findall("collision"):
            size_el = col.find("geometry/box/size")
            if size_el is None or not (size_el.text and size_el.text.strip()):
                continue  # skip non-box collisions (meshes, etc.)
            col_T = _compose(link_T, _pose_of(col))
            size = tuple(float(s) for s in size_el.text.split())[:3]
            out.append(BoxPrim(tuple(col_T[1]), _R_to_quat(col_T[0]), size, mname, lname))
    for sub in model.findall("model"):  # nested models, if any
        _walk_model(sub, model_T, out)


def parse_boxes(sdf_path: str | os.PathLike = DEPLOY_WORLD_SDF) -> list[BoxPrim]:
    """Parse all box collisions from the Deploy SDF world into world-frame 3D boxes."""
    sdf_path = Path(sdf_path)
    if not sdf_path.exists():
        raise FileNotFoundError(
            f"Deploy world SDF not found: {sdf_path}\n"
            "Set the DEPLOY_WORLD_SDF env var, or place the Gazebo world at "
            "deploy/tesla_assets/worlds/tesla_world_ketg_4."
        )
    root = ET.parse(sdf_path).getroot()
    world = root.find("world")
    if world is None:
        raise ValueError(f"{sdf_path} has no <world> element")
    out: list[BoxPrim] = []
    for model in world.findall("model"):
        _walk_model(model, _IDENTITY, out)
    return out


def world_bounds(boxes: list[BoxPrim]) -> tuple[Vec3, Vec3]:
    """Axis-aligned (min, max) over box centers — handy for camera framing."""
    xs = [b.center[0] for b in boxes]
    ys = [b.center[1] for b in boxes]
    zs = [b.center[2] for b in boxes]
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


# --------------------------------------------------------------------------- Isaac spawning
def spawn_deploy_world(
    root_prim: str = "/World/DeployWorld",
    sdf_path: str | os.PathLike = DEPLOY_WORLD_SDF,
    max_boxes: int = 0,
    static: bool = True,
    color: Vec3 = (0.62, 0.64, 0.70),
) -> int:
    """Spawn the Deploy world boxes as 3D Isaac colliders. Returns the number spawned.

    ``static=True`` (default) creates fixed colliders (no rigid body), matching the SDF
    ``<static>1</static>`` walls. ``max_boxes>0`` spawns only the first N (useful for fast smoke
    renders).
    """
    import isaaclab.sim as sim_utils  # local import: only needed when actually spawning

    boxes = parse_boxes(sdf_path)
    if max_boxes and max_boxes > 0:
        boxes = boxes[:max_boxes]

    material = sim_utils.PreviewSurfaceCfg(diffuse_color=color, roughness=0.8)
    collision = sim_utils.CollisionPropertiesCfg(collision_enabled=True)
    rigid = None if static else sim_utils.RigidBodyPropertiesCfg()

    for i, b in enumerate(boxes):
        cfg = sim_utils.CuboidCfg(
            size=tuple(b.size),
            visual_material=material,
            collision_props=collision,
            rigid_props=rigid,
        )
        cfg.func(f"{root_prim}/box_{i:04d}", cfg, translation=tuple(b.center), orientation=b.quat_wxyz)
    return len(boxes)


if __name__ == "__main__":  # stdlib self-check: `python world_sdf.py`
    bx = parse_boxes()
    lo, hi = world_bounds(bx)
    print(f"parsed {len(bx)} boxes from {DEPLOY_WORLD_SDF}")
    print(f"world bounds (center): min={tuple(round(v,2) for v in lo)} max={tuple(round(v,2) for v in hi)}")
    for b in bx[:3]:
        print(f"  e.g. {b.model}/{b.link}: center={tuple(round(v,2) for v in b.center)} size={b.size}")
