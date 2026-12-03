# isaac_marl

Low-level continuous-control multi-robot **active-SLAM** Isaac Lab task, built on the **Deploy
3D world** (`tesla_world_ketg_4`).

This is the physics evolution of the idealized goal-only Isaac task
(`Isaac-ActiveSLAM-Frontier-4A-Direct-v0` in `C:\IsaacLab`). Here the policy outputs base velocity
`[v, w]`, Isaac physics moves the robots, ray-cast LiDAR drives the occupancy/coverage loop, and the
world is the real Deploy Gazebo geometry — exactly the dynamics/sensor fidelity the Deploy README
(§1.11) wants from an Isaac migration. Robot/sensor/world specs come from the canonical Deploy
`config.py` via `shared_spec.py` (kept honest by the `/spec-sync` skill).

Task id: **`Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0`** (4 agents: LoCoBot×3 + Stretch×1).

## Layout

```
isaac_marl/
  isaac_marl/
    shared_spec.py        # canonical constants re-exported from deploy/marl/marl_explore/config.py
    world_sdf.py          # reconstruct tesla_world_ketg_4 SDF -> 3D Isaac box colliders
    tasks/active_slam_lowlevel/
      env.py              # ActiveSlamLowLevelEnv (DirectMARLEnv): low-level control + lidar + occupancy
      env_cfg.py          # spaces, sim/scene, world/lidar/reward params
      robots.py           # LoCoBot/Stretch ArticulationCfg + diff-drive [v,w]->wheels
      occupancy.py        # vectorized belief occupancy grid (active-SLAM signal)
      agents/skrl_{mappo,ippo}_cfg.yaml
  scripts/
    screenshot_world.py   # render a robot in the Deploy 3D world -> PNG  (RUNNABLE, no assets)
    train.py  play.py     # delegate to Isaac Lab's skrl train/play with the task registered
  assets/README.md        # what's bundled vs what needs local USDs
  outputs/                # rendered screenshots
```

## Setup

```bat
conda activate env_isaaclab
pip install -e isaac_marl
```

## Render the Deploy world + fleet (works fully offline)

Automated capture (saves a PNG and exits):

```bat
:: GUI mode is needed for image capture on this box (headless replicator capture is broken in 5.1)
python isaac_marl\scripts\screenshot_world.py --view top                  :: whole map + fleet -> outputs\deploy_world_top.png
python isaac_marl\scripts\screenshot_world.py --view hero --spawn_index 3 :: near the Stretch     -> outputs\deploy_world_proxy.png
```

Interactive viewer (you move the camera and screenshot yourself):

```bat
python isaac_marl\scripts\view_world.py                  :: top-down start
python isaac_marl\scripts\view_world.py --view fleet      :: 3/4 over the robots
python isaac_marl\scripts\view_world.py --view hero --spawn_index 3
```

In the viewer: navigate with the mouse (right-drag to fly with WASD, Alt+left-drag to orbit, scroll
to zoom). Press **P** to save `isaac_marl/outputs/manual_NNN.png`, or use the viewport's screenshot
button. Close the window to quit.

The fleet is 3 LoCoBot + 1 Stretch **dimensionally-faithful stand-ins** (sized from `config.py`;
real interbotix/stretch meshes aren't in the repo — see `assets/README.md`). Flags: `--max_boxes N`
(faster load), `--cam_back/--cam_height` (hero framing), `--robot {proxy,jetbot,carter}`
(jetbot/carter need Nucleus assets, offline here → falls back to proxy).

## Train (needs local robot USDs — see assets/README.md)

```bat
set LOCOBOT_USD=C:\path\to\locobot.usd
set STRETCH_USD=C:\path\to\stretch.usd
python isaac_marl\scripts\train.py --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 ^
    --algorithm MAPPO --headless --num_envs 16
```

## Status

- **Done & validated:** Deploy world 3D reconstruction (221 box colliders) + robot render in Isaac
  (`outputs/deploy_world_proxy.png`); task registration; constants in sync with Deploy (`/spec-sync`).
- **Scaffold (needs work):** the `DirectMARLEnv` lifecycle is implemented but constructing it needs
  local LoCoBot/Stretch USDs (cloud assets offline). TODO markers in `env.py` flag fidelity items:
  proper ray→occupancy log-odds, per-env world replication, contact-based collisions, reachable-area
  normalization, and matching wheel-joint/base-link names to the imported USDs.

## Gotchas

- Use the `env_isaaclab` conda python; the bare `python` is the Windows Store stub.
- Image capture works in **GUI** mode here, not headless (Isaac Sim 5.1 replicator/synthetic-data
  bug). `screenshot_world.py` hard-exits after saving because GUI `close()` can hang for minutes.
- The Omniverse asset server is offline → use procedural prims, not `GroundPlaneCfg`/Nucleus USDs.
