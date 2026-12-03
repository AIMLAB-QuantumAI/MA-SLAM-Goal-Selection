"""env.py — low-level continuous-control active-SLAM MARL environment (Deploy 3D world).

A ``DirectMARLEnv`` where 4 robots (LoCoBot x3 + Stretch x1) explore the reconstructed Deploy
Gazebo world. Each agent outputs a base twist ``[v, w]``; Isaac physics moves the robot; a ray-cast
LiDAR reveals the per-env occupancy grid; reward = newly-revealed free area. This is the physics
counterpart to the idealized goal-only Isaac task.

Status: structural SCAFFOLD. The Deploy world reconstruction + camera render are validated end-to-end
(see scripts/screenshot_world.py). Constructing this env needs local robot USDs (see robots.py /
assets/README.md), since the Omniverse asset server is offline here. TODO markers flag the pieces
that still need fidelity work (proper ray->occupancy integration, per-env world replication, contact
collisions, reachable-area normalization).
"""
from __future__ import annotations

import math

import torch

import isaaclab.sim as sim_utils
from isaaclab.assets import Articulation
from isaaclab.envs import DirectMARLEnv
from isaaclab.sensors import RayCaster, RayCasterCfg, patterns

from ... import shared_spec as S
from ...world_sdf import spawn_deploy_world
from . import robots as RB
from .env_cfg import ActiveSlamLowLevelEnvCfg
from .occupancy import FREE, OccupancyGrid


class ActiveSlamLowLevelEnv(DirectMARLEnv):
    cfg: ActiveSlamLowLevelEnvCfg

    def __init__(self, cfg: ActiveSlamLowLevelEnvCfg, render_mode: str | None = None, **kwargs):
        # must be set before super().__init__(): it calls _setup_scene() internally, which reads
        # self.types. self.cfg isn't assigned yet at this point either, so read the local `cfg`.
        self.types = [S.agent_type(i) for i in range(len(cfg.possible_agents))]
        super().__init__(cfg, render_mode, **kwargs)

        self.agent_names = list(self.cfg.possible_agents)
        self.spawns = torch.tensor(S.SPAWNS_WORLD, dtype=torch.float32, device=self.device)  # (R,2)

        self.occ = OccupancyGrid(
            self.num_envs, self.cfg.map_size, self.cfg.map_cell, self.cfg.map_origin_xy, self.device
        )
        self._prev_free = torch.zeros(self.num_envs, device=self.device)
        self._actions = {a: torch.zeros(self.num_envs, 2, device=self.device) for a in self.agent_names}

    # ------------------------------------------------------------------ scene
    def _setup_scene(self):
        # lights
        sim_utils.DomeLightCfg(intensity=1500.0, color=(0.9, 0.9, 0.95)).func(
            "/World/DomeLight", sim_utils.DomeLightCfg(intensity=1500.0, color=(0.9, 0.9, 0.95))
        )
        # procedural ground (asset-server offline -> no GroundPlaneCfg)
        ground = sim_utils.CuboidCfg(
            size=(80.0, 80.0, 0.2),
            visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.22, 0.22, 0.26)),
            collision_props=sim_utils.CollisionPropertiesCfg(),
        )
        ground.func("/World/ground", ground, translation=(0.0, 0.0, -0.1))

        # the Deploy 3D world (shared across envs; TODO: per-env replication)
        if self.cfg.use_deploy_world:
            spawn_deploy_world("/World/DeployWorld", self.cfg.deploy_world_sdf)

        # robots + per-robot lidar (needs local robot USDs -> see robots.py)
        self.robots: dict[str, Articulation] = {}
        self.lidars: dict[str, RayCaster] = {}
        for i, name in enumerate(self.cfg.possible_agents):
            rtype = self.types[i]
            sx, sy = S.SPAWNS_WORLD[i]
            robot = Articulation(RB.make_robot_cfg(f"/World/envs/env_.*/{name}", rtype, (sx, sy)))
            self.robots[name] = robot
            self.scene.articulations[name] = robot
            self.lidars[name] = RayCaster(self._lidar_cfg(name, rtype))
            self.scene.sensors[f"{name}_lidar"] = self.lidars[name]

        self.scene.clone_environments(copy_from_source=False)

    def _lidar_cfg(self, name: str, robot_type: int) -> RayCasterCfg:
        spec = S.LIDAR[robot_type]
        hmin, hmax = S.lidar_horizontal_fov_deg(robot_type)
        return RayCasterCfg(
            prim_path=f"/World/envs/env_.*/{name}/base_link",  # TODO: match the robot USD base link
            offset=RayCasterCfg.OffsetCfg(pos=(0.0, 0.0, 0.2)),
            attach_yaw_only=True,
            pattern_cfg=patterns.LidarPatternCfg(
                channels=1,
                vertical_fov_range=(0.0, 0.0),
                horizontal_fov_range=(hmin, hmax),
                horizontal_res=S.lidar_horizontal_res_deg(robot_type),
            ),
            max_distance=spec["range"],
            mesh_prim_paths=["/World/DeployWorld", "/World/ground"],
        )

    # ------------------------------------------------------------- physics step
    def _pre_physics_step(self, actions: dict[str, torch.Tensor]) -> None:
        self._actions = actions

    def _apply_action(self) -> None:
        # map each agent's [v, w] -> wheel joint velocity targets (diff drive)
        for i, name in enumerate(self.agent_names):
            rtype = self.types[i]
            a = self._actions[name]
            v, w = RB.clamp_twist(a[:, 0] * S.V_MAX[rtype], a[:, 1] * S.W_MAX[rtype], rtype)
            left, right = RB.diff_drive_wheel_speeds(v, w, rtype)
            robot = self.robots[name]
            targets = torch.stack([left, right], dim=-1)
            robot.set_joint_velocity_target(targets)  # joint order assumed [left, right]; TODO: index by name

    # --------------------------------------------------------------- observation
    def _get_observations(self) -> dict[str, torch.Tensor]:
        self._update_occupancy()
        obs = {}
        cov = self.occ.coverage()  # (E,)
        for i, name in enumerate(self.agent_names):
            rtype = self.types[i]
            scan = self._scan_sectors(name)                          # (E, N_SCAN)
            robot = self.robots[name]
            lin = robot.data.root_lin_vel_b[:, :2]                   # (E,2)
            ang = robot.data.root_ang_vel_b[:, 2:3]                  # (E,1)
            yaw = self._yaw(robot)                                   # (E,)
            heading = torch.stack([torch.sin(yaw), torch.cos(yaw)], dim=-1)
            type_oh = torch.zeros(self.num_envs, 2, device=self.device)
            type_oh[:, rtype] = 1.0
            obs[name] = torch.cat([scan, lin, ang, heading, cov[:, None], type_oh], dim=-1)
        return obs

    def _get_states(self) -> torch.Tensor:
        per = self._get_observations()
        cov = self.occ.coverage()[:, None]
        return torch.cat([per[a] for a in self.agent_names] + [cov], dim=-1)

    # -------------------------------------------------------------------- reward
    def _get_rewards(self) -> dict[str, torch.Tensor]:
        free_now = self.occ.known_free()
        new_free = (free_now - self._prev_free).clamp(min=0.0)
        self._prev_free = free_now
        team = self.cfg.w_explore * new_free / max(self.cfg.map_size, 1)   # shared exploration reward
        done_bonus = (self.occ.coverage() >= self.cfg.coverage_threshold).float() * self.cfg.completion_bonus
        rew = {}
        for name in self.agent_names:
            a = self._actions[name]
            vel_cost = self.cfg.w_velocity_cost * (a ** 2).sum(-1)
            time_cost = self.cfg.w_time
            rew[name] = team + done_bonus - vel_cost - time_cost  # TODO: per-agent difference reward + collisions
        return rew

    # --------------------------------------------------------------------- dones
    def _get_dones(self) -> tuple[dict[str, torch.Tensor], dict[str, torch.Tensor]]:
        terminated = self.occ.coverage() >= self.cfg.coverage_threshold
        truncated = self.episode_length_buf >= self.max_episode_length - 1
        return ({a: terminated for a in self.agent_names},
                {a: truncated for a in self.agent_names})

    # --------------------------------------------------------------------- reset
    def _reset_idx(self, env_ids):
        super()._reset_idx(env_ids)
        self.occ.reset(env_ids)
        self._prev_free[env_ids] = 0.0
        for i, name in enumerate(self.agent_names):
            robot = self.robots[name]
            root = robot.data.default_root_state[env_ids].clone()
            sx, sy = S.SPAWNS_WORLD[i]
            root[:, 0] = sx + self.scene.env_origins[env_ids, 0]
            root[:, 1] = sy + self.scene.env_origins[env_ids, 1]
            robot.write_root_pose_to_sim(root[:, :7], env_ids)
            robot.write_root_velocity_to_sim(root[:, 7:], env_ids)

    # --------------------------------------------------------------------- helpers
    def _yaw(self, robot: Articulation) -> torch.Tensor:
        q = robot.data.root_quat_w  # (E,4) wxyz
        w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
        return torch.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))

    def _scan_sectors(self, name: str) -> torch.Tensor:
        """Downsample the lidar hit distances to N_SCAN sectors, normalized by range."""
        lidar = self.lidars[name]
        hits = lidar.data.ray_hits_w                      # (E, B, 3)
        origin = lidar.data.pos_w[:, None, :]             # (E,1,3)
        dist = (hits - origin).norm(dim=-1)               # (E, B)
        dist = torch.nan_to_num(dist, nan=0.0, posinf=0.0)
        E, B = dist.shape
        n = self.cfg.n_scan
        per = max(1, B // n)
        dist = dist[:, : per * n].view(E, n, per).amin(dim=2)
        rng = S.LIDAR[self.types[self.agent_names.index(name)]]["range"]
        return (dist / rng).clamp(0.0, 1.0)

    def _update_occupancy(self) -> None:
        """Integrate every robot's lidar return into the shared occupancy belief."""
        for name in self.agent_names:
            lidar = self.lidars[name]
            hits = lidar.data.ray_hits_w[..., :2]                       # (E,B,2)
            origin = lidar.data.pos_w[:, :2]                            # (E,2)
            valid = torch.isfinite(hits).all(-1) & (
                (hits - origin[:, None, :]).norm(dim=-1) > 1e-3
            )
            self.occ.integrate_scan(origin, torch.nan_to_num(hits), valid)
