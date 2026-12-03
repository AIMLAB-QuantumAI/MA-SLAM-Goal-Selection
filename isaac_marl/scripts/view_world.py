"""view_world.py — interactive Isaac Lab viewer of the Deploy 3D world + fleet.

Opens the Isaac Sim GUI with the reconstructed Deploy world (``tesla_world_ketg_4``) and the 4-robot
fleet. Navigate freely with the mouse, then take screenshots yourself:

  * press **P** to save a PNG into ``isaac_marl/outputs/manual_NNN.png``, or
  * use the viewport toolbar's camera/screenshot button.

Run with the Isaac Lab python (GUI, so do NOT pass --headless):

    conda activate env_isaaclab
    python isaac_marl\\scripts\\view_world.py                 :: top-down start
    python isaac_marl\\scripts\\view_world.py --view fleet     :: 3/4 over the fleet
    python isaac_marl\\scripts\\view_world.py --view hero --spawn_index 3   :: near the Stretch

Mouse: hold the right button to fly (WASD), or Alt+left-drag to orbit, scroll to zoom.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from isaaclab.app import AppLauncher  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--view", default="top", choices=["top", "fleet", "hero"],
                    help="initial camera: top (whole map) | fleet (3/4 over robots) | hero (near one)")
parser.add_argument("--spawn_index", type=int, default=0, help="robot to frame in --view hero (0..3)")
parser.add_argument("--max_boxes", type=int, default=0, help="cap world boxes for a faster load (0 = all)")
AppLauncher.add_app_launcher_args(parser)
args = parser.parse_args()
args.headless = False         # interactive viewer needs the GUI
args.enable_cameras = True

app_launcher = AppLauncher(args)
simulation_app = app_launcher.app

# ---- after the app is up -------------------------------------------------------------------------
from isaaclab.sim import SimulationCfg, SimulationContext  # noqa: E402

from isaac_marl import scene_build as SB  # noqa: E402
from isaac_marl import shared_spec as S  # noqa: E402
from isaac_marl.world_sdf import DEPLOY_WORLD_SDF, parse_boxes, world_bounds  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "outputs"
OUT.mkdir(parents=True, exist_ok=True)
_shot = {"n": 0}


def save_shot() -> None:
    from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport
    vp = get_active_viewport()
    if vp is None:
        print("[view] no active viewport to capture")
        return
    _shot["n"] += 1
    out = OUT / f"manual_{_shot['n']:03d}.png"
    capture_viewport_to_file(vp, str(out))
    print(f"[view] saving {out}  (give it a second to write)")


def setup_camera(sim: SimulationContext) -> None:
    (lo, hi) = world_bounds(parse_boxes(DEPLOY_WORLD_SDF))
    cx, cy = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1])
    ex, ey = hi[0] - lo[0], hi[1] - lo[1]
    if args.view == "top":
        h = max(ex, ey) * 1.2 + 5.0
        sim.set_camera_view(eye=[cx, cy - 0.02 * h, h], target=[cx, cy, 0.0])
    elif args.view == "fleet":
        sim.set_camera_view(eye=[8.0 - 9.0, -1.0 - 9.0, 7.0], target=[8.0, -1.0, 0.4])
    else:
        sx, sy = S.SPAWNS_WORLD[args.spawn_index]
        sim.set_camera_view(eye=[sx - 4.0, sy - 4.0, 3.0], target=[sx, sy, 0.4])


def main() -> None:
    sim = SimulationContext(SimulationCfg(dt=1.0 / 60.0, device=args.device))
    n_boxes = SB.spawn_world(max_boxes=args.max_boxes)
    n_robots = SB.spawn_fleet()
    print(f"[view] spawned Deploy world ({n_boxes} boxes) + {n_robots} robots")
    sim.reset()
    setup_camera(sim)

    # hotkey: press P to capture the viewport
    try:
        import carb.input
        import omni.appwindow
        keyboard = omni.appwindow.get_default_app_window().get_keyboard()
        iface = carb.input.acquire_input_interface()

        def on_kbd(event, *_):
            if event.type == carb.input.KeyboardEventType.KEY_PRESS and event.input == carb.input.KeyboardInput.P:
                save_shot()
            return True

        _sub = iface.subscribe_to_keyboard_events(keyboard, on_kbd)  # noqa: F841 (keep alive)
    except Exception as exc:
        print(f"[view] P-hotkey unavailable ({exc}); use the viewport camera/screenshot button instead")

    print("=" * 72)
    print("[view] INTERACTIVE — move the camera with the mouse, press 'P' to save a screenshot")
    print("       (PNGs go to isaac_marl/outputs/). Close the window to quit.")
    print("=" * 72)
    while simulation_app.is_running():
        sim.step(render=True)


if __name__ == "__main__":
    try:
        main()
    finally:
        simulation_app.close()
