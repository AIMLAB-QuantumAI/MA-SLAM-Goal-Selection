"""probe_robot_usd.py -- TERRA T2 (V-03): extract the real robot physical spec from the USDs.

Opens the Deploy fleet USDs (read-only) and measures every C6 field directly from geometry/physics:
footprint, inscribed/circumscribed radius, height, LiDAR mount, wheel radius/base/joint-names, base
link, articulation root, DOF count, all joint names, total mass, and the USD hashes. Fields that
cannot be measured from a static USD (e.g. LiDAR max range, V_MAX/W_MAX) are recorded as ``null``
with a reason -- never guessed.

Also builds the mandatory ``drift_vs_deploy_config`` table (Deploy ``config.py`` COSTMAP.inscribed /
.radius / LIDAR.range / V_MAX / W_MAX vs USD measurement -> {deploy, usd, delta, verdict}) and a
``drift_vs_robots_py`` table (the ``robots.py`` WHEEL_* estimates vs USD).

Outputs:
  * ``isaac_marl/configs/active_exploration/robot_spec_3d_v1.json``  (C6 artifact)
  * ``docs/agents/logs/TERRA/robot_usd_inventory.json``              (raw per-robot inventory)

Notes / constraints (repo CLAUDE.md, AGENT_PREAMBLE):
  * ``pxr`` is only importable once the Kit runtime is up, so this boots a **headless, no-camera**
    Isaac app first, then imports pxr. Isaac imports are DEFERRED so ``--help`` / ``py_compile`` work
    on any interpreter.
  * The USDs and everything under ``environment/**`` are opened READ-ONLY; nothing is written there.
  * stdout is ASCII-only (cp949 console); the process hard-exits with ``os._exit(0)`` after writing.

Usage:
    conda activate env_isaaclab
    python isaac_marl\\tools\\probe_robot_usd.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
import traceback
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC = REPO_ROOT / "isaac_marl" / "configs" / "active_exploration" / "robot_spec_3d_v1.json"
DEFAULT_INVENTORY = REPO_ROOT / "docs" / "agents" / "logs" / "TERRA" / "robot_usd_inventory.json"
DEPLOY_CONFIG = REPO_ROOT / "deploy" / "marl" / "marl_explore" / "config.py"

# The two Deploy-fleet robot USDs (top-level reference crates that pull in configuration/*.usd).
ROBOTS = [
    {"key": "locobot", "type_id": 0, "type_name": "TYPE_LOCOBOT",
     "usd": REPO_ROOT / "environment" / "rrt_marl" / "usd" / "locobot_wx250s.usd"},
    {"key": "stretch", "type_id": 1, "type_name": "TYPE_STRETCH",
     "usd": REPO_ROOT / "environment" / "rrt_marl" / "usd" / "stretch.usd"},
]

# geometric drift tolerance for radii/footprint [m]: within -> OK, else -> DRIFT
GEOM_TOL_M = 0.02


def _log(msg: str) -> None:
    try:
        print("[robot_usd] " + msg, flush=True)
    except Exception:
        pass


def _sha256(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def _load_deploy_config() -> dict:
    """Load the canonical Deploy config.py the same way shared_spec.py does (no package import)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("deploy_marl_config", str(DEPLOY_CONFIG))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return {
        "COSTMAP": dict(mod.COSTMAP),
        "LIDAR": {t: dict(v) for t, v in mod.LIDAR.items()},
        "V_MAX": dict(mod.V_MAX),
        "W_MAX": dict(mod.W_MAX),
        "CELL": mod.CELL,
    }


# --------------------------------------------------------------------------------------------------
# USD helpers (pxr available only after the app boots)
# --------------------------------------------------------------------------------------------------
def _all_purposes():
    from pxr import UsdGeom

    return [UsdGeom.Tokens.default_, UsdGeom.Tokens.render, UsdGeom.Tokens.proxy, UsdGeom.Tokens.guide]


def _bbox(stage, prim_path: str):
    """World-space axis-aligned bbox for a prim subtree; None if empty/invalid."""
    from pxr import Usd, UsdGeom

    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return None
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), _all_purposes(), useExtentsHint=False)
    r = cache.ComputeWorldBound(prim).ComputeAlignedRange()
    if r.IsEmpty():
        return None
    mn, mx = r.GetMin(), r.GetMax()
    return {"min": [mn[0], mn[1], mn[2]], "max": [mx[0], mx[1], mx[2]],
            "ext": [mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2]]}


def _world_xform(stage, prim_path: str):
    """World translation + rpy (XYZ euler, rad) + quat for a prim; None if invalid."""
    from pxr import Usd, UsdGeom

    prim = stage.GetPrimAtPath(prim_path)
    if not prim or not prim.IsValid():
        return None
    m = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    t = m.ExtractTranslation()
    q = m.ExtractRotationQuat()
    w = q.GetReal()
    im = q.GetImaginary()
    x, y, z = im[0], im[1], im[2]
    # quaternion -> intrinsic XYZ euler (roll, pitch, yaw)
    roll = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y))
    pitch = math.asin(max(-1.0, min(1.0, 2.0 * (w * y - z * x))))
    yaw = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
    return {"translation": [t[0], t[1], t[2]], "rpy": [roll, pitch, yaw],
            "quat_wxyz": [w, x, y, z]}


def _traverse(stage):
    from pxr import Usd

    return list(stage.Traverse(Usd.TraverseInstanceProxies(Usd.PrimAllPrimsPredicate)))


def _extract_robot(stage, usd_path: Path) -> dict:
    """Pull the full C6 field set + raw inventory from one composed robot stage."""
    from pxr import UsdGeom, UsdPhysics

    default_prim = stage.GetDefaultPrim()
    root_path = str(default_prim.GetPath()) if default_prim else ""

    prims = _traverse(stage)
    art_roots, rigid_bodies, joints, movable_joints, masses = [], [], [], [], []
    mass_total = 0.0
    for p in prims:
        tn = str(p.GetTypeName())
        if p.HasAPI(UsdPhysics.ArticulationRootAPI):
            art_roots.append(str(p.GetPath()))
        if p.HasAPI(UsdPhysics.RigidBodyAPI):
            rigid_bodies.append({"name": p.GetName(), "path": str(p.GetPath())})
        if p.HasAPI(UsdPhysics.MassAPI):
            m = UsdPhysics.MassAPI(p).GetMassAttr().Get()
            if m:
                masses.append({"name": p.GetName(), "mass": float(m)})
                mass_total += float(m)
        if "Joint" in tn and tn.startswith("Physics"):
            jt = tn.replace("Physics", "").replace("Joint", "")
            rec = {"name": p.GetName(), "type": jt, "path": str(p.GetPath())}
            joints.append(rec)
            if jt in ("Revolute", "Prismatic"):
                movable_joints.append(rec)

    # --- articulation root & base link ---
    articulation_root_path = art_roots[0] if art_roots else None
    base_link_name, base_link_path = _resolve_base_link(rigid_bodies)

    # --- footprint from base collision subtree (fallback: base subtree) ---
    footprint = None
    fp_source = None
    for cand in ([base_link_path + "/collisions", base_link_path] if base_link_path else []):
        bb = _bbox(stage, cand)
        if bb:
            footprint = bb
            fp_source = cand
            break
    fp_xy = [footprint["ext"][0], footprint["ext"][1]] if footprint else None
    inscribed = 0.5 * min(fp_xy) if fp_xy else None
    circumscribed = 0.5 * math.hypot(fp_xy[0], fp_xy[1]) if fp_xy else None

    # --- height from whole-robot bbox ---
    whole = _bbox(stage, root_path)
    height = whole["ext"][2] if whole else None

    # --- lidar mount ---
    lidar_path = _resolve_lidar(prims)
    lidar_x = _world_xform(stage, lidar_path) if lidar_path else None

    # --- wheels ---
    wheel_links = _resolve_wheel_links(rigid_bodies)      # {"left": path, "right": path}
    wheel_joint_names = _resolve_wheel_joints(movable_joints)
    wheel_radius, wheel_base, wheel_detail = _wheel_geometry(stage, wheel_links)

    all_joint_names = [j["name"] for j in joints]

    return {
        "usd_path": str(usd_path).replace("\\", "/"),
        "usd_sha256": _sha256(usd_path),
        "composed_layer_sha256": _layer_hashes(stage),
        "world_up_axis": str(UsdGeom.GetStageUpAxis(stage)),
        "meters_per_unit": UsdGeom.GetStageMetersPerUnit(stage),
        "default_prim": root_path,
        "articulation_root_path": articulation_root_path,
        "base_link_name": base_link_name,
        "base_link_path": base_link_path,
        "footprint_extent_xy": fp_xy,
        "footprint_source_prim": fp_source,
        "footprint_bbox": footprint,
        "inscribed_radius": inscribed,
        "circumscribed_radius": circumscribed,
        "height": height,
        "whole_robot_bbox": whole,
        "lidar_prim_path": lidar_path,
        "lidar_mount_xyz": lidar_x["translation"] if lidar_x else None,
        "lidar_mount_rpy": lidar_x["rpy"] if lidar_x else None,
        "lidar_mount_note": None if lidar_x else "no lidar/laser frame prim resolved",
        "wheel_radius": wheel_radius,
        "wheel_base": wheel_base,
        "wheel_joint_names": wheel_joint_names,
        "wheel_detail": wheel_detail,
        "dof_count": len(movable_joints),
        "movable_joint_names": [j["name"] for j in movable_joints],
        "all_joint_names": all_joint_names,
        "n_joints_total": len(joints),
        "n_rigid_bodies": len(rigid_bodies),
        "mass_total": mass_total if mass_total > 0 else None,
        # raw inventory (for the inventory file)
        "_inventory": {
            "articulation_roots": art_roots,
            "rigid_bodies": rigid_bodies,
            "joints": joints,
            "masses": masses,
        },
    }


def _resolve_base_link(rigid_bodies):
    """Base link = the rigid body whose leaf name ends with 'base_link' (shortest path wins)."""
    cands = [rb for rb in rigid_bodies if rb["name"].endswith("base_link")]
    if not cands:
        return None, None
    cands.sort(key=lambda rb: len(rb["path"]))
    return cands[0]["name"], cands[0]["path"]


def _resolve_lidar(prims):
    """LiDAR mount frame = a link-level Xform whose leaf name is a laser/lidar frame (not vis/coll)."""
    best = None
    for p in prims:
        name = p.GetName().lower()
        path = str(p.GetPath()).lower()
        if "/visuals/" in path or "/collisions/" in path:
            continue
        if str(p.GetTypeName()) != "Xform":
            continue
        if name in ("laser", "laser_frame_link") or name.endswith("laser_frame_link") \
                or (("lidar" in name or "laser" in name) and name.endswith("link")):
            # prefer the more specific *_frame_link, else first laser/lidar frame
            if best is None or "frame" in name:
                best = str(p.GetPath())
    return best


def _resolve_wheel_links(rigid_bodies):
    out = {}
    for side in ("left", "right"):
        for rb in rigid_bodies:
            n = rb["name"].lower()
            if "wheel" in n and side in n and not any(b in n for b in ("drop", "caster", "omni")):
                out[side] = rb["path"]
                break
    return out


def _resolve_wheel_joints(movable_joints):
    out = {}
    for side in ("left", "right"):
        for j in movable_joints:
            n = j["name"].lower()
            if j["type"] == "Revolute" and "wheel" in n and side in n \
                    and not any(b in n for b in ("drop", "caster")):
                out[side] = j["name"]
                break
    return [out.get("left"), out.get("right")]


def _wheel_geometry(stage, wheel_links):
    """radius = 0.5*max bbox extent of a wheel link; base = |y_L - y_R| of wheel origins."""
    detail = {}
    radii = []
    positions = {}
    for side, path in wheel_links.items():
        bb = _bbox(stage, path)
        xf = _world_xform(stage, path)
        detail[side] = {"path": path, "bbox": bb, "origin": xf["translation"] if xf else None}
        if bb:
            radii.append(0.5 * max(bb["ext"]))
        if xf:
            positions[side] = xf["translation"]
    wheel_radius = round(sum(radii) / len(radii), 5) if radii else None
    wheel_base = None
    if "left" in positions and "right" in positions:
        wheel_base = round(abs(positions["left"][1] - positions["right"][1]), 5)
    return wheel_radius, wheel_base, detail


def _layer_hashes(stage) -> dict:
    """sha256 of every on-disk layer the composed stage uses (full provenance)."""
    out = {}
    try:
        for layer in stage.GetUsedLayers():
            ident = layer.realPath or layer.identifier
            p = Path(ident) if ident else None
            if p and p.exists() and p.is_file():
                out[p.name] = _sha256(p)
    except Exception as exc:  # noqa: BLE001
        out["_error"] = f"{type(exc).__name__}: {exc}"
    return out


# --------------------------------------------------------------------------------------------------
# Drift tables
# --------------------------------------------------------------------------------------------------
def _verdict_geom(delta):
    return "OK" if delta is not None and abs(delta) <= GEOM_TOL_M else "DRIFT"


def build_drift_tables(specs: dict, deploy: dict, robots_py: dict):
    """Return (drift_vs_deploy_config, drift_vs_robots_py)."""
    drift_deploy = []
    for r in ROBOTS:
        key, t = r["key"], r["type_id"]
        s = specs[key]
        cm = deploy["COSTMAP"][t]
        # inscribed (geometric, comparable)
        usd_ins = s["inscribed_radius"]
        d = None if usd_ins is None else round(usd_ins - cm["inscribed"], 4)
        drift_deploy.append({"robot": key, "type_id": t, "field": "COSTMAP.inscribed",
                             "deploy": cm["inscribed"], "usd": _r(usd_ins), "delta": d,
                             "verdict": _verdict_geom(d)})
        # circumscribed / radius (geometric, comparable)
        usd_circ = s["circumscribed_radius"]
        d = None if usd_circ is None else round(usd_circ - cm["radius"], 4)
        drift_deploy.append({"robot": key, "type_id": t, "field": "COSTMAP.radius(circumscribed)",
                             "deploy": cm["radius"], "usd": _r(usd_circ), "delta": d,
                             "verdict": _verdict_geom(d)})
        # LiDAR range -- not geometric, not in static USD
        drift_deploy.append({"robot": key, "type_id": t, "field": "LIDAR.range",
                             "deploy": deploy["LIDAR"][t]["range"], "usd": None, "delta": None,
                             "verdict": "UNVERIFIABLE",
                             "note": "LiDAR max range is a sensor param, not encoded in the static USD "
                                     "geometry (the USD carries only a mount frame; *_sensor.usd has no "
                                     "range attr)."})
        # V_MAX / W_MAX -- dynamic limits, not static geometry
        for fld, table in (("V_MAX", deploy["V_MAX"]), ("W_MAX", deploy["W_MAX"])):
            drift_deploy.append({"robot": key, "type_id": t, "field": fld,
                                 "deploy": table[t], "usd": None, "delta": None,
                                 "verdict": "UNVERIFIABLE",
                                 "note": "Velocity cap is a control limit, not derivable from static "
                                         "USD geometry."})

    drift_robots = []
    for r in ROBOTS:
        key, t = r["key"], r["type_id"]
        s = specs[key]
        # wheel_radius
        est = robots_py["WHEEL_RADIUS"].get(t)
        d = None if s["wheel_radius"] is None else round(s["wheel_radius"] - est, 4)
        drift_robots.append({"robot": key, "type_id": t, "field": "wheel_radius",
                             "robots_py": est, "usd": s["wheel_radius"], "delta": d,
                             "verdict": _verdict_geom(d)})
        # wheel_base
        est = robots_py["WHEEL_BASE"].get(t)
        d = None if s["wheel_base"] is None else round(s["wheel_base"] - est, 4)
        drift_robots.append({"robot": key, "type_id": t, "field": "wheel_base",
                             "robots_py": est, "usd": s["wheel_base"], "delta": d,
                             "verdict": _verdict_geom(d)})
        # wheel_joint_names (exact-match)
        est_names = list(robots_py["WHEEL_JOINTS"].get(t, ()))
        usd_names = s["wheel_joint_names"]
        match = est_names == usd_names
        drift_robots.append({"robot": key, "type_id": t, "field": "wheel_joint_names",
                             "robots_py": est_names, "usd": usd_names, "delta": None,
                             "verdict": "OK" if match else "DRIFT"})
    return drift_deploy, drift_robots


def _r(v, n=5):
    return round(v, n) if isinstance(v, (int, float)) else v


# --------------------------------------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="probe_robot_usd.py",
        description="Extract the C6 robot spec from the real Deploy USDs and build the drift tables. "
                    "Isaac imports are deferred so --help works without Isaac installed.")
    p.add_argument("--output-spec", default=str(DEFAULT_SPEC),
                   help="C6 spec JSON output (default: configs/active_exploration/robot_spec_3d_v1.json)")
    p.add_argument("--output-inventory", default=str(DEFAULT_INVENTORY),
                   help="raw inventory JSON (default: docs/agents/logs/TERRA/robot_usd_inventory.json)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    # robots.py estimates (import the module text values without importing the package tree)
    robots_py = _load_robots_py_estimates()
    deploy = _load_deploy_config()

    # boot headless (no cameras) so pxr is importable
    _log("launching headless Isaac app (no cameras) for USD inspection ...")
    from isaaclab.app import AppLauncher

    app = AppLauncher(headless=True).app  # noqa: F841  (kept alive until os._exit)
    _log("app up; importing pxr")
    from pxr import Usd

    specs = {}
    inventory = {}
    for r in ROBOTS:
        usd_path = r["usd"]
        _log(f"opening {r['key']}: {usd_path}")
        if not usd_path.exists():
            specs[r["key"]] = {"_error": f"USD not found: {usd_path}"}
            continue
        stage = Usd.Stage.Open(str(usd_path))
        if stage is None:
            specs[r["key"]] = {"_error": f"Usd.Stage.Open returned None: {usd_path}"}
            continue
        full = _extract_robot(stage, usd_path)
        inventory[r["key"]] = {"type_id": r["type_id"], **full.pop("_inventory"),
                               "usd_path": full["usd_path"], "usd_sha256": full["usd_sha256"]}
        full["type_id"] = r["type_id"]
        full["type_name"] = r["type_name"]
        specs[r["key"]] = full

    drift_deploy, drift_robots = build_drift_tables(specs, deploy, robots_py)

    n_drift = sum(1 for d in drift_deploy + drift_robots if d["verdict"] == "DRIFT")
    spec_doc = {
        "contract": "C6",
        "artifact": "robot_spec_3d_v1.json",
        "status_note": "C6 is DRAFT (no frozen field schema). Fields per TERRA T2 task spec; all "
                       "values MEASURED from the real USDs. Unverifiable fields are null + reason.",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "produced_by": "isaac_marl/tools/probe_robot_usd.py",
        "canonical_config_source": str(DEPLOY_CONFIG).replace("\\", "/"),
        "geom_drift_tolerance_m": GEOM_TOL_M,
        "robots": specs,
        "drift_vs_deploy_config": drift_deploy,
        "drift_vs_robots_py": drift_robots,
        "drift_summary": {"n_drift_rows": n_drift,
                          "n_unverifiable": sum(1 for d in drift_deploy if d["verdict"] == "UNVERIFIABLE")},
    }

    Path(args.output_spec).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_spec).write_text(json.dumps(spec_doc, indent=2), encoding="utf-8")
    _log("wrote spec: " + args.output_spec)

    inv_doc = {"generated_at": spec_doc["generated_at"],
               "produced_by": "isaac_marl/tools/probe_robot_usd.py", "robots": inventory}
    Path(args.output_inventory).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output_inventory).write_text(json.dumps(inv_doc, indent=2), encoding="utf-8")
    _log("wrote inventory: " + args.output_inventory)
    _log(f"DRIFT rows: {n_drift}")

    sys.stdout.flush()
    import os

    os._exit(0)


def _load_robots_py_estimates() -> dict:
    """Read WHEEL_RADIUS / WHEEL_BASE / WHEEL_JOINTS from robots.py WITHOUT importing isaaclab.

    robots.py imports isaaclab at module top, so we parse the three literal assignments via ast
    rather than importing the module (which would need the app and pull in isaaclab).
    """
    import ast

    src = (REPO_ROOT / "isaac_marl" / "isaac_marl" / "tasks" / "active_slam_lowlevel"
           / "robots.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    wanted = {"WHEEL_RADIUS", "WHEEL_BASE", "WHEEL_JOINTS"}
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id in wanted:
            # keys are TYPE_LOCOBOT(0)/TYPE_STRETCH(1); values are literals -> eval keys to 0/1
            d = {}
            for k, v in zip(node.value.keys, node.value.values):
                key = 0 if getattr(k, "attr", getattr(k, "id", "")) == "TYPE_LOCOBOT" else 1
                d[key] = ast.literal_eval(v)
            out[node.targets[0].id] = d
    return out


if __name__ == "__main__":
    raise SystemExit(main())
