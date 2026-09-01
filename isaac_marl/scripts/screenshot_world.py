"""screenshot_world.py — render a robot / the fleet in the Deploy 3D world inside Isaac Lab.

Reconstructs the Deploy Gazebo world (``tesla_world_ketg_4``) as 3D Isaac colliders, spawns the
fleet, aims the viewport camera, renders, and saves a PNG via the Omniverse viewport-capture
utility (the replicator/synthetic-data sensor path is brittle on headless Isaac Sim 5.1).

For an interactive viewer where you move the camera and screenshot yourself, use
``scripts/view_world.py`` instead.

    conda activate env_isaaclab
    python isaac_marl\\scripts\\screenshot_world.py --view top         :: whole map + fleet (top-down)
    python isaac_marl\\scripts\\screenshot_world.py --view hero --spawn_index 3   :: near the Stretch

Progress + any error are written to ``isaac_marl/outputs/_screenshot_status.txt``.
"""
from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

OUT_DIR = Path(__file__).resolve().parents[1] / "outputs"
STATUS = OUT_DIR / "_screenshot_status.txt"


def log(msg: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(STATUS, "a", encoding="utf-8") as f:
        f.write(msg + "\n")
        f.flush()
    print("[screenshot] " + msg, flush=True)


from isaaclab.app import AppLauncher  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--output", default=None, help="output PNG path (default: isaac_marl/outputs/...)")
parser.add_argument("--robot", default="proxy", choices=["proxy", "jetbot", "carter"],
                    help="proxy = faithful Deploy stand-in; jetbot/carter need Nucleus assets (offline here)")
parser.add_argument("--view", default="hero", choices=["hero", "top"],
                    help="hero = 3/4 view near one robot; top = top-down view of the whole map + fleet")
parser.add_argument("--spawn_index", type=int, default=0, help="which Deploy spawn (0..3) to frame in hero view")
parser.add_argument("--max_boxes", type=int, default=0, help="cap world boxes for a faster render (0 = all)")
parser.add_argument("--settle_steps", type=int, default=40, help="render frames before capture")
parser.add_argument("--cam_back", type=float, default=2.0, help="camera distance behind the robot (m)")
parser.add_argument("--cam_height", type=float, default=5.0, help="camera height (m)")
parser.add_argument("--width", type=int, default=1280)
parser.add_argument("--height", type=int, default=720)
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.enable_cameras = True

OUT_DIR.mkdir(parents=True, exist_ok=True)
STATUS.write_text("", encoding="utf-8")
log(f"launching Isaac (view={args.view}, robot={args.robot}, device={getattr(args, 'device', '?')})")

app_launcher = AppLauncher(args)
simulation_app = app_launcher.app
log("app up")

# ---- after the app is up -------------------------------------------------------------------------
import math  # noqa: E402

from isaaclab.sim import SimulationCfg, SimulationContext  # noqa: E402

from isaac_marl import scene_build as SB  # noqa: E402
from isaac_marl import shared_spec as S  # noqa: E402
from isaac_marl.world_sdf import DEPLOY_WORLD_SDF, parse_boxes, world_bounds  # noqa: E402


def capture_viewport(out: Path) -> None:
    from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport
    vp = get_active_viewport()
    if vp is None:
        raise RuntimeError("no active viewport (headless render kit did not provide one)")
    if out.exists():
        out.unlink()
    capture_viewport_to_file(vp, str(out))
    for _ in range(200):
        simulation_app.update()
        if out.exists() and out.stat().st_size > 0:
            return
    raise RuntimeError("viewport capture did not produce a file")


def top_view(width: int, height_px: int, override_h: float = 0.0):
    (lo, hi) = world_bounds(parse_boxes(DEPLOY_WORLD_SDF))
    cx, cy = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1])
    ex, ey = hi[0] - lo[0], hi[1] - lo[1]
    aspect = width / max(height_px, 1)
    hfov = math.radians(60.0)
    vfov = 2 * math.atan(math.tan(hfov / 2) / aspect)
    h = max((ex / 2) / math.tan(hfov / 2), (ey / 2) / math.tan(vfov / 2)) * 1.15 + 2.0
    if override_h and override_h > 10.0:
        h = override_h
    log(f"top view: center=({cx:.1f},{cy:.1f}) extent=({ex:.1f}x{ey:.1f}) height={h:.1f}")
    return [cx, cy - 0.02 * h, h], [cx, cy, 0.0]


def main() -> None:
    log("creating SimulationContext")
    sim = SimulationContext(SimulationCfg(dt=1.0 / 60.0, device=args.device))

    log("spawning world + lights")
    n_boxes = SB.spawn_world(max_boxes=args.max_boxes)
    log(f"spawned {n_boxes} Deploy-world boxes")

    if args.view == "top":
        SB.spawn_fleet()
        log("placed the 4-robot fleet at Deploy spawns")
    else:
        sx, sy = S.SPAWNS_WORLD[args.spawn_index]
        placed = args.robot != "proxy" and SB.spawn_usd_robot("/World/Robot", sx, sy, args.robot)
        if not placed:
            if args.robot != "proxy":
                log(f"USD robot '{args.robot}' unavailable (offline); using faithful proxy")
            SB.spawn_proxy_robot("/World/Robot", sx, sy, S.agent_type(args.spawn_index))
        log(f"robot placed at spawn {args.spawn_index} = ({sx}, {sy})")

    log("sim.reset()")
    sim.reset()

    log("aiming viewport camera")
    if args.view == "top":
        eye, target = top_view(args.width, args.height, args.cam_height)
    else:
        sx, sy = S.SPAWNS_WORLD[args.spawn_index]
        eye = [sx - args.cam_back, sy - args.cam_back, args.cam_height]
        target = [sx, sy, 0.4]
    sim.set_camera_view(eye=eye, target=target)

    log(f"rendering {args.settle_steps} frames")
    for _ in range(args.settle_steps):
        sim.step(render=True)

    default_name = "deploy_world_top.png" if args.view == "top" else f"deploy_world_{args.robot}.png"
    out = Path(args.output) if args.output else (OUT_DIR / default_name)
    out.parent.mkdir(parents=True, exist_ok=True)
    log("capturing viewport")
    capture_viewport(out)
    log(f"SAVED {out}")


if __name__ == "__main__":
    # simulation_app.close() can hang for minutes on GUI shutdown; the PNG is on disk by then.
    try:
        main()
        log("done (fast exit)")
        sys.stdout.flush()
        os._exit(0)
    except Exception:
        log("ERROR:\n" + traceback.format_exc())
        sys.stdout.flush()
        os._exit(1)
