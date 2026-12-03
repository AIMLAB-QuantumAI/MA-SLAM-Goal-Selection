# isaac_marl assets

## Deploy world (included, no download needed)

The 3D simulation world is the Deploy Gazebo world, reconstructed at runtime from
`deploy/tesla_assets/worlds/tesla_world_ketg_4` by
[`world_sdf.py`](../isaac_marl/world_sdf.py). It parses the 221 inline box colliders (composing
model→link→collision poses) into 3D Isaac cuboids — no external mesh/USD assets are required.

Proof it works: [`scripts/screenshot_world.py`](../scripts/screenshot_world.py) renders a robot in
this world (see `outputs/deploy_world_proxy.png`).

## Robot USDs (required for training the env, not for the world/screenshot)

The Omniverse/Nucleus asset server is **offline** on this machine, so cloud robot USDs (Jetbot,
Carter, etc.) and `GroundPlaneCfg` do not resolve. To train `ActiveSlamLowLevelEnv` you need local
USDs for the Deploy fleet:

1. Convert the robot URDFs to USD with Isaac Lab's URDF importer:
   - **LoCoBot** (Interbotix XSLocobot on a Create3 base) ×3
   - **Stretch** (Hello Robot) ×1
2. Point the env at them via environment variables:
   ```bat
   set LOCOBOT_USD=C:\path\to\locobot.usd
   set STRETCH_USD=C:\path\to\stretch.usd
   ```
3. Set the base link name + wheel joint names in
   [`tasks/active_slam_lowlevel/robots.py`](../isaac_marl/tasks/active_slam_lowlevel/robots.py)
   (`WHEEL_JOINTS`) and the lidar `prim_path` base-link in
   [`tasks/active_slam_lowlevel/env.py`](../isaac_marl/tasks/active_slam_lowlevel/env.py)
   (`_lidar_cfg`) to match the imported USD.

**Local copy (2026-09-21):** converted LoCoBot WX250s and Stretch USDs, the Tesla world and furniture are in
[`usd/`](usd/README.md) (git-ignored; provenance and checksums are in that README). Point `LOCOBOT_USD` at
`usd/locobot_wx250s.usd` and `STRETCH_USD` at `usd/stretch.usd`. The joint/link names have **not** been checked against
`robots.py` yet, so step 3 above is still open.

Until then, the world + screenshot path works fully offline; the training env constructs but cannot
spawn real articulations.
