# TASK-019 Isaac 3D Vendor Asset Contract

- Status: `PASS`
- Schema: `task019-isaac3d-asset-contract-v1`
- Isaac Sim launched: `True`
- PhysX interface available: `True`
- CUDA device: `NVIDIA GeForce RTX 5070 Ti`

## Referenced assets

| Role | Path | Bytes | SHA-256 |
|---|---|---:|---|
| world_collision | `environment/rrt_marl/usd/tesla_world.usd` | 36514 | `1e4d4003e3daa490ddc9db858454630da06dbc0d9b71fff3a19400d7785ddcad` |
| world_textured | `environment/rrt_marl/usd/tesla_world_textured.usd` | 65682 | `ef53f468f57d9c5b2c95849d8f427921b2d01b3aa4c064469e9196eaa2b74bf0` |
| locobot | `environment/rrt_marl/usd/locobot_wx250s.usd` | 1462 | `84c1d71eba36fbd8f1470680f42bc134cf2cbed9d2f48ada2e57ba0e555f7cbd` |
| stretch | `environment/rrt_marl/usd/stretch.usd` | 1456 | `30d75deeb95d7627f15a1de6e3907e332bdcd2a6171f7841547be2b57d172ace` |

## locobot

- Default prim: `/locobot`
- Up axis / metres per unit: `Z` / `1.0`
- Articulation root: `/locobot/locobot_base_footprint`
- Base body: `locobot_base_link` (`/locobot/locobot_base_link`)
- Wheel joints: `{'left': 'left_wheel_joint', 'right': 'right_wheel_joint'}`
- Wheel indices: `{'left': 11, 'right': 12}`
- Rigid bodies / joints: `47` / `46`
- LiDAR/sensor candidates: `['/locobot/joints/lidar', '/locobot/joints/lidar_tower', '/locobot/locobot_laser_frame_link', '/locobot/locobot_lidar_tower_link']`
- Missing references: `['OmniPBR.mdl']`
- Unresolved payloads: `[]`
- Collision API / drive API: `True` / `True`
- Minimum contract valid: `True`

## stretch

- Default prim: `/stretch`
- Up axis / metres per unit: `Z` / `1.0`
- Articulation root: `/stretch/base_link`
- Base body: `base_link` (`/stretch/base_link`)
- Wheel joints: `{'left': 'joint_left_wheel', 'right': 'joint_right_wheel'}`
- Wheel indices: `{'left': 2, 'right': 11}`
- Rigid bodies / joints: `13` / `12`
- LiDAR/sensor candidates: `['/stretch/base_link/laser']`
- Missing references: `['OmniPBR.mdl']`
- Unresolved payloads: `[]`
- Collision API / drive API: `True` / `True`
- Minimum contract valid: `True`

## Interpretation

This is runtime-observed read-only USD composition evidence. Joint indices are the stable
indices in the composed movable-joint inventory recorded by this inspection; the physical
session must still verify that Isaac Lab resolves the same names before commanding them.
