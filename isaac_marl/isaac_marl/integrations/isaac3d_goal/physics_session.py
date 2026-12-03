"""Deferred-import Isaac Lab / PhysX session for physical TASK-019 goal execution."""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Sequence

import numpy as np

from .actuation import make_wheel_actuator_cfg, wheel_target_polarity
from .asset_contract import Isaac3DGoalConfig, RobotBinding, runtime_relative_prim
from .errors import Isaac3DContractError, Isaac3DSceneError, Isaac3DSensorError
from .goal_follower import WheelCommand
from .occupancy_projection import ProjectedScan, sector_scan_from_hits
from .stage_overrides import (
    configure_locobot_support_collision,
    configure_planar_root_rotation_lock,
    configure_stretch_base_mesh_collision,
    configure_stretch_frictionless_sphere_support,
)


SCENE_NAMESPACE = "/World/Task019"
LOCOBOT_FINGER_JOINT_LIMITS = (
    ("left_finger", (0.015, 0.037)),
    ("right_finger", (-0.037, -0.015)),
)
LOCOBOT_FINGER_INITIAL_POSITIONS = (
    ("left_finger", 0.026),
    ("right_finger", -0.026),
)
OBSTACLE_CONTACT_MIN_PLANAR_FORCE_N = 5.0
OBSTACLE_CONTACT_PLANAR_TO_VERTICAL_RATIO = 1.0


def initial_joint_positions_for_robot(robot_key: str) -> dict[str, float]:
    """Return an independent Isaac Lab initial-joint mapping for one robot binding."""

    if robot_key == "locobot":
        return dict(LOCOBOT_FINGER_INITIAL_POSITIONS)
    if robot_key == "stretch":
        return {}
    raise Isaac3DContractError(f"unknown robot binding key: {robot_key!r}")


def validated_episode_reset_targets(
    spawns_xy: Sequence[Sequence[float]],
    headings_rad: Sequence[float],
) -> tuple[np.ndarray, np.ndarray]:
    """Return independent finite `(4,2)` XY and `(4,)` yaw reset targets."""

    spawns = np.asarray(spawns_xy, dtype=np.float64)
    headings = np.asarray(headings_rad, dtype=np.float64)
    if spawns.shape != (4, 2) or headings.shape != (4,):
        raise Isaac3DContractError(
            f"episode reset requires spawns (4,2) and headings (4,), got {spawns.shape}/{headings.shape}"
        )
    if not np.isfinite(spawns).all() or not np.isfinite(headings).all():
        raise Isaac3DContractError("episode reset targets must be finite")
    return spawns.copy(), headings.copy()


@dataclass(frozen=True)
class PhysicalState:
    root_position_xyz: np.ndarray
    root_roll_rad: np.ndarray
    root_pitch_rad: np.ndarray
    root_yaw_rad: np.ndarray
    root_linear_velocity_xyz: np.ndarray
    root_angular_velocity_xyz: np.ndarray
    wheel_measured_radps: np.ndarray
    contact_force_norm: np.ndarray
    contact_state: np.ndarray


@dataclass(frozen=True)
class SensorFrame:
    projected_scan: ProjectedScan
    sector_scan: np.ndarray
    beam_counts: tuple[int, ...]
    hit_counts: tuple[int, ...]
    contact_force_norm: np.ndarray
    contact_state: np.ndarray


def roll_pitch_yaw_from_wxyz(quaternion: np.ndarray) -> tuple[float, float, float]:
    """Return intrinsic XYZ roll/pitch/yaw for one finite WXYZ quaternion."""

    w, x, y, z = (float(value) for value in quaternion)
    if not all(math.isfinite(value) for value in (w, x, y, z)):
        raise Isaac3DSceneError("root quaternion contains NaN/Inf")
    roll = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y))
    pitch_sine = max(-1.0, min(1.0, 2.0 * (w * y - z * x)))
    pitch = math.asin(pitch_sine)
    yaw = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
    return roll, pitch, yaw


def never_tip_projected_root_state(
    position_xyz: np.ndarray,
    quaternion_wxyz: np.ndarray,
    linear_velocity_xyz: np.ndarray,
    angular_velocity_xyz: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Remove only roll/pitch pose and angular velocity from one finite root state."""

    position = np.asarray(position_xyz, dtype=np.float64)
    quaternion = np.asarray(quaternion_wxyz, dtype=np.float64)
    linear = np.asarray(linear_velocity_xyz, dtype=np.float64)
    angular = np.asarray(angular_velocity_xyz, dtype=np.float64)
    if (
        position.shape != (3,)
        or quaternion.shape != (4,)
        or linear.shape != (3,)
        or angular.shape != (3,)
    ):
        raise Isaac3DContractError(
            "never-tip projection requires position(3), quaternion(4), linear(3), angular(3)"
        )
    if not all(np.isfinite(value).all() for value in (position, quaternion, linear, angular)):
        raise Isaac3DSceneError("never-tip projection input contains NaN/Inf")
    roll, pitch, yaw = roll_pitch_yaw_from_wxyz(quaternion)
    half_yaw = 0.5 * yaw
    pose = np.concatenate((
        position.copy(),
        np.asarray([math.cos(half_yaw), 0.0, 0.0, math.sin(half_yaw)]),
    ))
    velocity = np.concatenate((
        linear.copy(),
        np.asarray([0.0, 0.0, float(angular[2])]),
    ))
    return pose, velocity, max(abs(roll), abs(pitch))


def contact_force_and_obstacle_state(force_xyz: np.ndarray) -> tuple[float, bool]:
    """Preserve full-force telemetry while rejecting vertical support as obstacle contact."""

    force = np.asarray(force_xyz, dtype=np.float64)
    if force.ndim < 1 or force.shape[-1] != 3:
        raise Isaac3DSensorError(f"contact force shape must end in XYZ; got {force.shape}")
    if not np.isfinite(force).all():
        raise Isaac3DSensorError("contact force contains NaN/Inf")
    full_norm = float(np.linalg.norm(force))
    planar_norm = float(np.linalg.norm(force[..., :2]))
    vertical_norm = float(np.linalg.norm(force[..., 2]))
    obstacle = (
        planar_norm > OBSTACLE_CONTACT_MIN_PLANAR_FORCE_N
        and planar_norm
        > OBSTACLE_CONTACT_PLANAR_TO_VERTICAL_RATIO * vertical_norm
    )
    return full_norm, bool(obstacle)


class Isaac3DPhysicsSession:
    """One non-vectorized physical scene; AppLauncher must already be alive."""

    def __init__(
        self,
        config: Isaac3DGoalConfig,
        bindings: dict[str, RobotBinding],
    ) -> None:
        self.config = config
        self.bindings = dict(bindings)
        self.collision_world_source_usd = config.world_usd
        self.visual_world_source_usd = config.textured_world_usd
        self.world_spawn_record: dict[str, object] | None = None
        self.sim = None
        self.robots: list[object] = []
        self.lidars: list[object] = []
        self.contacts: list[object] = []
        self.robot_spawn_roots: list[str] = []
        self.wheel_joint_ids: list[tuple[int, int]] = []
        self.wheel_joint_names: list[tuple[str, str]] = []
        self.support_collision_overrides: list[dict[str, object]] = []
        self.planar_root_overrides: list[dict[str, object]] = []
        self.last_wheel_targets = np.zeros((config.robot_count, 2), dtype=np.float64)
        self.physics_steps = 0
        self.episode_reset_count = 0
        self.episode_reset_finalization_count = 0
        self.upright_projection_count = 0
        self.upright_projection_position_change_max_m = 0.0
        self.upright_projection_yaw_change_max_rad = 0.0
        self.upright_projection_linear_velocity_change_max_mps = 0.0
        self.upright_projection_yaw_velocity_change_max_radps = 0.0
        self.upright_projection_max_removed_tilt_rad = 0.0
        self.ideal_navigation_batch_count = 0
        self.ideal_navigation_pose_write_count = 0
        self.ideal_navigation_forward_count = 0
        self.ideal_navigation_max_target_error_m = 0.0
        self.presentation_pose_batch_count = 0
        self.presentation_pose_write_count = 0
        self.presentation_forward_count = 0
        self.presentation_max_target_error_m = 0.0
        self.scene_constructed = False

    @staticmethod
    def _robot_binding(index: int, bindings: dict[str, RobotBinding]) -> RobotBinding:
        return bindings["locobot" if index < 3 else "stretch"]

    def setup(self) -> None:
        if self.scene_constructed:
            raise Isaac3DSceneError("physical session setup may be called only once")
        try:
            import torch
            import isaaclab.sim as sim_utils
            import omni.usd
            from pxr import PhysxSchema, UsdPhysics, UsdShade
            from isaaclab.actuators import IdealPDActuatorCfg, ImplicitActuatorCfg
            from isaaclab.assets import Articulation, ArticulationCfg
            from isaaclab.sensors import ContactSensor, ContactSensorCfg
            from isaaclab.sensors.ray_caster import MultiMeshRayCaster, MultiMeshRayCasterCfg, patterns
        except Exception as exc:
            raise Isaac3DSceneError(f"Isaac Lab runtime import failed after AppLauncher: {exc}") from exc

        self._torch = torch
        sim_cfg = sim_utils.SimulationCfg(dt=self.config.physics_dt, device=self.config.device)
        self.sim = sim_utils.SimulationContext(sim_cfg)

        world_cfg = sim_utils.UsdFileCfg(
            usd_path=str(self.collision_world_source_usd),
            visible=False,
        )
        world_cfg.func(f"{SCENE_NAMESPACE}/World", world_cfg)
        visual_world_cfg = sim_utils.UsdFileCfg(
            usd_path=str(self.visual_world_source_usd),
            collision_props=sim_utils.CollisionPropertiesCfg(
                collision_enabled=False
            ),
        )
        visual_world_cfg.func(f"{SCENE_NAMESPACE}/WorldVisuals", visual_world_cfg)
        self.world_spawn_record = {
            "collision_prim_path": f"{SCENE_NAMESPACE}/World",
            "collision_source_usd": str(self.collision_world_source_usd),
            "visual_prim_path": f"{SCENE_NAMESPACE}/WorldVisuals",
            "visual_source_usd": str(self.visual_world_source_usd),
            "active_collision_world_instances": 1,
            "collision_world_visible": False,
            "visual_world_instances": 1,
            "visual_layer_collision_enabled": False,
        }

        for robot_index in range(self.config.robot_count):
            binding = self._robot_binding(robot_index, self.bindings)
            asset = self.config.locobot_usd if robot_index < 3 else self.config.stretch_usd
            spawn_root = f"{SCENE_NAMESPACE}/Robots/robot_{robot_index}"
            self.robot_spawn_roots.append(spawn_root)
            robot_cfg = ArticulationCfg(
                prim_path=spawn_root,
                spawn=sim_utils.UsdFileCfg(
                    usd_path=str(asset),
                    activate_contact_sensors=True,
                    rigid_props=sim_utils.RigidBodyPropertiesCfg(
                        disable_gravity=False,
                        max_depenetration_velocity=2.0,
                    ),
                    articulation_props=sim_utils.ArticulationRootPropertiesCfg(
                        enabled_self_collisions=False,
                        solver_position_iteration_count=8,
                        solver_velocity_iteration_count=2,
                    ),
                ),
                init_state=ArticulationCfg.InitialStateCfg(
                    pos=(
                        self.config.spawns_xy[robot_index][0],
                        self.config.spawns_xy[robot_index][1],
                        0.05,
                    ),
                    rot=(1.0, 0.0, 0.0, 0.0),
                    joint_pos=initial_joint_positions_for_robot(binding.key),
                ),
                actuators={
                    "wheels": make_wheel_actuator_cfg(
                        binding.key,
                        binding.wheel_names,
                        implicit_cfg_type=ImplicitActuatorCfg,
                        ideal_pd_cfg_type=IdealPDActuatorCfg,
                    )
                },
            )
            robot = Articulation(robot_cfg)
            self.robots.append(robot)
            if binding.key == "locobot":
                self.support_collision_overrides.append(
                    configure_locobot_support_collision(
                        stage=omni.usd.get_context().get_stage(),
                        spawn_root=spawn_root,
                        default_prim=binding.default_prim,
                        robot_key=binding.key,
                        make_uninstanceable=sim_utils.make_uninstanceable,
                        usd_physics=UsdPhysics,
                    )
                )
            elif binding.key == "stretch":
                self.support_collision_overrides.append(
                    configure_stretch_frictionless_sphere_support(
                        stage=omni.usd.get_context().get_stage(),
                        spawn_root=spawn_root,
                        default_prim=binding.default_prim,
                        robot_key=binding.key,
                        material_path=f"{SCENE_NAMESPACE}/Materials/stretch_caster_{robot_index}",
                        material_cfg=sim_utils.RigidBodyMaterialCfg(
                            static_friction=0.0,
                            dynamic_friction=0.0,
                            restitution=0.0,
                            friction_combine_mode="min",
                            restitution_combine_mode="min",
                        ),
                        make_uninstanceable=sim_utils.make_uninstanceable,
                        bind_physics_material=sim_utils.bind_physics_material,
                        usd_physics=UsdPhysics,
                        usd_shade=UsdShade,
                    )
                )
                self.support_collision_overrides.append(
                    configure_stretch_base_mesh_collision(
                        stage=omni.usd.get_context().get_stage(),
                        spawn_root=spawn_root,
                        default_prim=binding.default_prim,
                        robot_key=binding.key,
                        make_uninstanceable=sim_utils.make_uninstanceable,
                        usd_physics=UsdPhysics,
                    )
                )
            self.planar_root_overrides.append(
                configure_planar_root_rotation_lock(
                    stage=omni.usd.get_context().get_stage(),
                    spawn_root=spawn_root,
                    default_prim=binding.default_prim,
                    constraint_body_prim=binding.base_body_prim,
                    robot_key=binding.key,
                    physx_schema=PhysxSchema,
                    usd_physics=UsdPhysics,
                )
            )

            lidar_prim = runtime_relative_prim(
                spawn_root, binding.default_prim, binding.lidar_body_prim
            )
            fov_degrees = math.degrees(self.config.lidar_fov_rad[robot_index])
            angle_min_degrees = math.degrees(self.config.lidar_angle_min_rad[robot_index])
            angle_max_degrees = angle_min_degrees + fov_degrees
            # LidarPatternCfg excludes the repeated endpoint for a 360 degree scan,
            # but includes both endpoints for narrower fields of view.
            intervals = (
                self.config.lidar_beams[robot_index]
                if math.isclose(fov_degrees, 360.0, abs_tol=1e-6)
                else self.config.lidar_beams[robot_index] - 1
            )
            resolution_degrees = fov_degrees / intervals
            lidar_cfg = MultiMeshRayCasterCfg(
                prim_path=lidar_prim,
                mesh_prim_paths=[
                    MultiMeshRayCasterCfg.RaycastTargetCfg(
                        prim_expr=f"{SCENE_NAMESPACE}/World",
                        is_shared=True,
                        merge_prim_meshes=True,
                        track_mesh_transforms=False,
                    )
                ],
                ray_alignment="base",
                pattern_cfg=patterns.LidarPatternCfg(
                    channels=1,
                    vertical_fov_range=(0.0, 0.0),
                    horizontal_fov_range=(angle_min_degrees, angle_max_degrees),
                    horizontal_res=resolution_degrees,
                ),
                max_distance=self.config.lidar_ranges[robot_index],
                debug_vis=False,
            )
            self.lidars.append(MultiMeshRayCaster(lidar_cfg))

            base_prim = runtime_relative_prim(
                spawn_root, binding.default_prim, binding.base_body_prim
            )
            self.contacts.append(
                ContactSensor(
                    ContactSensorCfg(
                        prim_path=base_prim,
                        update_period=0.0,
                        history_length=1,
                        track_air_time=False,
                        debug_vis=False,
                    )
                )
            )

        self.sim.reset()
        for _ in range(10):
            self.sim.step(render=False)
            self.physics_steps += 1
            for robot in self.robots:
                robot.update(self.config.physics_dt)
            self._project_locobot_never_tip_state()

        for robot_index, robot in enumerate(self.robots):
            binding = self._robot_binding(robot_index, self.bindings)
            ids, names = robot.find_joints(list(binding.wheel_names), preserve_order=True)
            if list(names) != list(binding.wheel_names) or len(ids) != 2 or ids[0] == ids[1]:
                raise Isaac3DSceneError(
                    f"robot {robot_index} wheel resolution mismatch: ids={ids}, names={names}, "
                    f"contract={binding.wheel_names}"
                )
            self.wheel_joint_ids.append((int(ids[0]), int(ids[1])))
            self.wheel_joint_names.append((str(names[0]), str(names[1])))
        if len(self.robots) != 4 or sum(len(ids) for ids in self.wheel_joint_ids) != 8:
            raise Isaac3DSceneError("TASK-019 requires four articulations and eight resolved wheels")
        self.scene_constructed = True

    def _require_ready(self) -> None:
        if not self.scene_constructed or self.sim is None:
            raise Isaac3DSceneError("physical session is not set up")

    def reset_episode(
        self,
        *,
        spawns_xy: Sequence[Sequence[float]],
        headings_rad: Sequence[float],
        settle_steps: int = 20,
    ) -> PhysicalState:
        """Explicitly reset all four articulations before a new episode.

        This is the sole runtime boundary that writes navigation position or yaw. Navigation
        remains exclusively wheel-driven through :meth:`step_commands`; the separate never-tip
        projection copies position/yaw exactly and removes only LoCoBot roll/pitch state.
        """

        self._require_ready()
        spawns, headings = validated_episode_reset_targets(spawns_xy, headings_rad)
        if isinstance(settle_steps, bool) or not isinstance(settle_steps, int) or settle_steps < 1:
            raise Isaac3DContractError("settle_steps must be an integer >= 1")
        for index, robot in enumerate(self.robots):
            root_pose = robot.data.default_root_state[:, :7].clone()
            root_pose[:, 0] = float(spawns[index, 0])
            root_pose[:, 1] = float(spawns[index, 1])
            root_pose[:, 2] = 0.05
            half_yaw = 0.5 * float(headings[index])
            root_pose[:, 3] = math.cos(half_yaw)
            root_pose[:, 4] = 0.0
            root_pose[:, 5] = 0.0
            root_pose[:, 6] = math.sin(half_yaw)
            root_velocity = self._torch.zeros_like(robot.data.default_root_state[:, 7:])
            joint_position = robot.data.default_joint_pos.clone()
            joint_velocity = self._torch.zeros_like(robot.data.default_joint_vel)
            robot.write_root_pose_to_sim(root_pose)
            robot.write_root_velocity_to_sim(root_velocity)
            robot.write_joint_state_to_sim(joint_position, joint_velocity)
            ids = list(self.wheel_joint_ids[index])
            robot.reset()
            robot.set_joint_velocity_target(
                self._torch.zeros((1, 2), dtype=self._torch.float32, device=self.config.device),
                joint_ids=ids,
            )
        for sensor in (*self.lidars, *self.contacts):
            sensor.reset()
        self.last_wheel_targets.fill(0.0)
        for _ in range(settle_steps):
            for robot in self.robots:
                robot.write_data_to_sim()
            self.sim.step(render=False)
            self.physics_steps += 1
            for robot in self.robots:
                robot.update(self.config.physics_dt)
            self._project_locobot_never_tip_state()
        # Settling may push a clearance-qualified spawn away from its frozen all-zero heading.
        # Finish the explicit reset boundary by reasserting the requested root/joint state and
        # zero command without advancing physics.  The next simulator advance is therefore the
        # first wheel-driven navigation step; no such state write exists in step_commands().
        for index, robot in enumerate(self.robots):
            root_pose = robot.data.default_root_state[:, :7].clone()
            root_pose[:, 0] = float(spawns[index, 0])
            root_pose[:, 1] = float(spawns[index, 1])
            root_pose[:, 2] = 0.05
            half_yaw = 0.5 * float(headings[index])
            root_pose[:, 3] = math.cos(half_yaw)
            root_pose[:, 4] = 0.0
            root_pose[:, 5] = 0.0
            root_pose[:, 6] = math.sin(half_yaw)
            root_velocity = self._torch.zeros_like(robot.data.default_root_state[:, 7:])
            joint_position = robot.data.default_joint_pos.clone()
            joint_velocity = self._torch.zeros_like(robot.data.default_joint_vel)
            robot.write_root_pose_to_sim(root_pose)
            robot.write_root_velocity_to_sim(root_velocity)
            robot.write_joint_state_to_sim(joint_position, joint_velocity)
            robot.reset()
            robot.set_joint_velocity_target(
                self._torch.zeros((1, 2), dtype=self._torch.float32, device=self.config.device),
                joint_ids=list(self.wheel_joint_ids[index]),
            )
        for sensor in (*self.lidars, *self.contacts):
            sensor.reset()
        self.last_wheel_targets.fill(0.0)
        self.episode_reset_finalization_count += 1
        self.episode_reset_count += 1
        return self.state()

    def _project_locobot_never_tip_state(self) -> None:
        """Project only LoCoBot roll/pitch state after one completed PhysX substep."""

        for robot in self.robots[:3]:
            position = robot.data.root_pos_w[0].detach().cpu().numpy().astype(np.float64)
            quaternion = robot.data.root_quat_w[0].detach().cpu().numpy().astype(np.float64)
            linear = robot.data.root_lin_vel_w[0].detach().cpu().numpy().astype(np.float64)
            angular = robot.data.root_ang_vel_w[0].detach().cpu().numpy().astype(np.float64)
            _, _, yaw_before = roll_pitch_yaw_from_wxyz(quaternion)
            root_pose, root_velocity, removed_tilt = never_tip_projected_root_state(
                position, quaternion, linear, angular
            )
            _, _, yaw_after = roll_pitch_yaw_from_wxyz(root_pose[3:])
            yaw_delta = math.atan2(
                math.sin(yaw_after - yaw_before),
                math.cos(yaw_after - yaw_before),
            )
            self.upright_projection_position_change_max_m = max(
                self.upright_projection_position_change_max_m,
                float(np.max(np.abs(root_pose[:3] - position))),
            )
            self.upright_projection_yaw_change_max_rad = max(
                self.upright_projection_yaw_change_max_rad,
                abs(yaw_delta),
            )
            self.upright_projection_linear_velocity_change_max_mps = max(
                self.upright_projection_linear_velocity_change_max_mps,
                float(np.max(np.abs(root_velocity[:3] - linear))),
            )
            self.upright_projection_yaw_velocity_change_max_radps = max(
                self.upright_projection_yaw_velocity_change_max_radps,
                abs(float(root_velocity[5] - angular[2])),
            )
            self.upright_projection_max_removed_tilt_rad = max(
                self.upright_projection_max_removed_tilt_rad,
                removed_tilt,
            )
            robot.write_root_pose_to_sim(self._torch.as_tensor(
                root_pose[None, :], dtype=self._torch.float32, device=self.config.device
            ))
            robot.write_root_velocity_to_sim(self._torch.as_tensor(
                root_velocity[None, :], dtype=self._torch.float32, device=self.config.device
            ))
            self.upright_projection_count += 1

    def _contact_data(self) -> tuple[np.ndarray, np.ndarray]:
        force_norm = np.zeros(self.config.robot_count, dtype=np.float64)
        state = np.zeros(self.config.robot_count, dtype=np.bool_)
        for index, sensor in enumerate(self.contacts):
            sensor.update(self.config.physics_dt, force_recompute=True)
            forces = sensor.data.net_forces_w
            if forces is None:
                raise Isaac3DSensorError(f"contact sensor {index} returned no net-force tensor")
            value, obstacle = contact_force_and_obstacle_state(
                forces.detach().cpu().numpy()
            )
            force_norm[index] = value
            state[index] = obstacle
        return force_norm, state

    def state(self) -> PhysicalState:
        self._require_ready()
        positions = np.zeros((4, 3), dtype=np.float64)
        roll = np.zeros(4, dtype=np.float64)
        pitch = np.zeros(4, dtype=np.float64)
        yaw = np.zeros(4, dtype=np.float64)
        linear = np.zeros((4, 3), dtype=np.float64)
        angular = np.zeros((4, 3), dtype=np.float64)
        wheel_velocity = np.zeros((4, 2), dtype=np.float64)
        for index, robot in enumerate(self.robots):
            robot.update(self.config.physics_dt)
            positions[index] = robot.data.root_pos_w[0].detach().cpu().numpy()
            roll[index], pitch[index], yaw[index] = roll_pitch_yaw_from_wxyz(
                robot.data.root_quat_w[0].detach().cpu().numpy()
            )
            linear[index] = robot.data.root_lin_vel_w[0].detach().cpu().numpy()
            angular[index] = robot.data.root_ang_vel_w[0].detach().cpu().numpy()
            ids = list(self.wheel_joint_ids[index])
            wheel_velocity[index] = robot.data.joint_vel[0, ids].detach().cpu().numpy()
        force, contact = self._contact_data()
        arrays = (positions, roll, pitch, yaw, linear, angular, wheel_velocity, force)
        if not all(np.isfinite(array).all() for array in arrays):
            raise Isaac3DSceneError("physical state contains NaN/Inf")
        return PhysicalState(
            root_position_xyz=positions,
            root_roll_rad=roll,
            root_pitch_rad=pitch,
            root_yaw_rad=yaw,
            root_linear_velocity_xyz=linear,
            root_angular_velocity_xyz=angular,
            wheel_measured_radps=wheel_velocity,
            contact_force_norm=force,
            contact_state=contact,
        )

    def read_sensors(self, *, frame_token: int) -> SensorFrame:
        self._require_ready()
        origins = np.zeros((4, 3), dtype=np.float64)
        hits: list[np.ndarray] = []
        directions: list[np.ndarray] = []
        sectors = np.zeros((4, 16), dtype=np.float32)
        beam_counts: list[int] = []
        hit_counts: list[int] = []
        for robot_index, lidar in enumerate(self.lidars):
            lidar.update(self.config.control_decimation * self.config.physics_dt, force_recompute=True)
            data = lidar.data
            if data.pos_w is None or data.quat_w is None or data.ray_hits_w is None:
                raise Isaac3DSensorError(f"RayCaster {robot_index} did not produce data")
            origin = data.pos_w[0].detach().cpu().numpy().astype(np.float64)
            quaternion = data.quat_w[0].detach().cpu().numpy().astype(np.float64)
            hit = data.ray_hits_w[0].detach().cpu().numpy().astype(np.float64)
            expected = self.config.lidar_beams[robot_index]
            if hit.shape != (expected, 3):
                raise Isaac3DSensorError(
                    f"RayCaster {robot_index} shape {hit.shape} != expected {(expected, 3)}"
                )
            del quaternion
            direction = lidar._ray_directions_w[0, :, :2].detach().cpu().numpy().astype(np.float64)
            if direction.shape != (expected, 2) or not np.isfinite(direction).all():
                raise Isaac3DSensorError(
                    f"RayCaster {robot_index} directions {direction.shape} are invalid"
                )
            origins[robot_index] = origin
            hits.append(hit)
            directions.append(direction)
            sectors[robot_index] = sector_scan_from_hits(
                origin,
                hit,
                max_range_m=self.config.lidar_ranges[robot_index],
            )
            valid = np.isfinite(hit).all(axis=1)
            beam_counts.append(int(hit.shape[0]))
            hit_counts.append(int(valid.sum()))
        force, contact = self._contact_data()
        return SensorFrame(
            projected_scan=ProjectedScan(
                origins_xyz=origins,
                hit_positions_xyz=tuple(hits),
                ray_directions_xy=tuple(directions),
                max_ranges_m=tuple(self.config.lidar_ranges),
                frame_token=int(frame_token),
            ),
            sector_scan=sectors,
            beam_counts=tuple(beam_counts),
            hit_counts=tuple(hit_counts),
            contact_force_norm=force,
            contact_state=contact,
        )

    def apply_ideal_planar_poses(
        self,
        *,
        target_xy: np.ndarray,
        target_yaw_rad: np.ndarray,
        charged_path_distance_m: np.ndarray,
    ) -> PhysicalState:
        """Apply one explicit collision-agnostic ideal-path navigation boundary.

        This method is deliberately separate from :meth:`step_commands`. It is used only by the
        user-authorized ideal-path training variant, writes root XY/yaw with zero root velocity and
        zero wheel targets, and calls ``SimulationContext.forward`` without advancing PhysX time.
        The caller must charge path distance and simulated time before requesting the pose update.
        """

        self._require_ready()
        targets = np.asarray(target_xy, dtype=np.float64)
        yaws = np.asarray(target_yaw_rad, dtype=np.float64)
        charged = np.asarray(charged_path_distance_m, dtype=np.float64)
        if targets.shape != (4, 2) or yaws.shape != (4,) or charged.shape != (4,):
            raise Isaac3DContractError(
                "ideal navigation requires target_xy (4,2), target_yaw_rad (4,), "
                "and charged_path_distance_m (4,)"
            )
        if not all(np.isfinite(value).all() for value in (targets, yaws, charged)):
            raise Isaac3DContractError("ideal navigation targets must be finite")
        if np.any(charged < 0.0):
            raise Isaac3DContractError("ideal navigation charged path distance must be non-negative")
        before_xy = np.asarray([
            robot.data.root_pos_w[0, :2].detach().cpu().numpy()
            for robot in self.robots
        ], dtype=np.float64)
        displacement = np.linalg.norm(targets - before_xy, axis=1)
        if np.any(displacement > charged + 1e-6):
            raise Isaac3DContractError(
                "ideal navigation pose displacement exceeds charged BFS path distance"
            )
        for index, robot in enumerate(self.robots):
            current_z = float(robot.data.root_pos_w[0, 2].detach().cpu())
            half_yaw = 0.5 * float(yaws[index])
            root_pose = self._torch.tensor(
                [[
                    float(targets[index, 0]), float(targets[index, 1]), current_z,
                    math.cos(half_yaw), 0.0, 0.0, math.sin(half_yaw),
                ]],
                dtype=self._torch.float32,
                device=self.config.device,
            )
            root_velocity = self._torch.zeros(
                (1, 6), dtype=self._torch.float32, device=self.config.device
            )
            robot.write_root_pose_to_sim(root_pose)
            robot.write_root_velocity_to_sim(root_velocity)
            robot.set_joint_velocity_target(
                self._torch.zeros((1, 2), dtype=self._torch.float32, device=self.config.device),
                joint_ids=list(self.wheel_joint_ids[index]),
            )
            robot.write_data_to_sim()
        self.last_wheel_targets.fill(0.0)
        self.sim.forward()
        self.ideal_navigation_batch_count += 1
        self.ideal_navigation_pose_write_count += len(self.robots)
        self.ideal_navigation_forward_count += 1
        state = self.state()
        target_error = np.linalg.norm(state.root_position_xyz[:, :2] - targets, axis=1)
        self.ideal_navigation_max_target_error_m = max(
            self.ideal_navigation_max_target_error_m, float(target_error.max(initial=0.0))
        )
        if float(target_error.max(initial=0.0)) > 1e-5:
            raise Isaac3DSceneError("ideal navigation pose target was not applied exactly")
        return state

    def apply_presentation_planar_poses(
        self,
        *,
        target_xy: np.ndarray,
        target_yaw_rad: np.ndarray,
    ) -> PhysicalState:
        """Render one evidence-only pose sample without advancing physics or reading sensors.

        This path is deliberately excluded from ideal-navigation counters.  The checkpoint recorder
        must restore the exact source endpoint with :meth:`apply_ideal_planar_poses` before the next
        RayCaster observation or policy decision.
        """

        self._require_ready()
        targets = np.asarray(target_xy, dtype=np.float64)
        yaws = np.asarray(target_yaw_rad, dtype=np.float64)
        if targets.shape != (4, 2) or yaws.shape != (4,):
            raise Isaac3DContractError(
                "presentation poses require target_xy (4,2) and target_yaw_rad (4,)"
            )
        if not np.isfinite(targets).all() or not np.isfinite(yaws).all():
            raise Isaac3DContractError("presentation pose targets must be finite")
        for index, robot in enumerate(self.robots):
            current_z = float(robot.data.root_pos_w[0, 2].detach().cpu())
            half_yaw = 0.5 * float(yaws[index])
            root_pose = self._torch.tensor(
                [[
                    float(targets[index, 0]), float(targets[index, 1]), current_z,
                    math.cos(half_yaw), 0.0, 0.0, math.sin(half_yaw),
                ]],
                dtype=self._torch.float32,
                device=self.config.device,
            )
            root_velocity = self._torch.zeros(
                (1, 6), dtype=self._torch.float32, device=self.config.device
            )
            robot.write_root_pose_to_sim(root_pose)
            robot.write_root_velocity_to_sim(root_velocity)
            robot.set_joint_velocity_target(
                self._torch.zeros((1, 2), dtype=self._torch.float32, device=self.config.device),
                joint_ids=list(self.wheel_joint_ids[index]),
            )
            robot.write_data_to_sim()
        self.last_wheel_targets.fill(0.0)
        self.sim.forward()
        self.presentation_pose_batch_count += 1
        self.presentation_pose_write_count += len(self.robots)
        self.presentation_forward_count += 1
        state = self.state()
        target_error = np.linalg.norm(state.root_position_xyz[:, :2] - targets, axis=1)
        self.presentation_max_target_error_m = max(
            self.presentation_max_target_error_m,
            float(target_error.max(initial=0.0)),
        )
        if float(target_error.max(initial=0.0)) > 1e-5:
            raise Isaac3DSceneError("presentation pose target was not applied exactly")
        return state

    def step_commands(self, commands: Sequence[WheelCommand]) -> PhysicalState:
        self._require_ready()
        if len(commands) != self.config.robot_count:
            raise Isaac3DSceneError("wheel-command count must equal four")
        for command in commands:
            index = int(command.robot_index)
            if command.joint_ids != self.wheel_joint_ids[index]:
                raise Isaac3DSceneError(
                    f"robot {index} command joint IDs {command.joint_ids} do not match runtime IDs "
                    f"{self.wheel_joint_ids[index]}"
                )
            polarity = wheel_target_polarity(
                self._robot_binding(index, self.bindings).key
            )
            target = self._torch.tensor(
                [[
                    command.left_wheel_radps * polarity[0],
                    command.right_wheel_radps * polarity[1],
                ]],
                dtype=self._torch.float32,
                device=self.config.device,
            )
            if not bool(self._torch.isfinite(target).all()):
                raise Isaac3DSceneError(f"robot {index} wheel target contains NaN/Inf")
            self.robots[index].set_joint_velocity_target(
                target,
                joint_ids=list(command.joint_ids),
            )
            self.last_wheel_targets[index] = target.detach().cpu().numpy()[0]
        for _ in range(self.config.control_decimation):
            for robot in self.robots:
                robot.write_data_to_sim()
            self.sim.step(render=False)
            self.physics_steps += 1
            for robot in self.robots:
                robot.update(self.config.physics_dt)
        self._project_locobot_never_tip_state()
        return self.state()

    @property
    def articulation_count(self) -> int:
        return len(self.robots)


__all__ = [
    "Isaac3DPhysicsSession",
    "LOCOBOT_FINGER_INITIAL_POSITIONS",
    "LOCOBOT_FINGER_JOINT_LIMITS",
    "OBSTACLE_CONTACT_MIN_PLANAR_FORCE_N",
    "OBSTACLE_CONTACT_PLANAR_TO_VERTICAL_RATIO",
    "PhysicalState",
    "SCENE_NAMESPACE",
    "SensorFrame",
    "contact_force_and_obstacle_state",
    "initial_joint_positions_for_robot",
    "never_tip_projected_root_state",
    "roll_pitch_yaw_from_wxyz",
    "validated_episode_reset_targets",
]
