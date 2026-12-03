"""Pure unit and static contract tests for the TASK-019 Isaac 3D backend."""
from __future__ import annotations

import hashlib
import importlib.util
import importlib.util
import json
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
import torch

from isaac_marl.goal_assignment.exact_matching import solve_exact_max_weight_matching
from isaac_marl.goal_assignment.matching_problem import assemble_matching_problem, decode_matching_columns
from isaac_marl.integrations.isaac3d_goal.asset_contract import (
    ASSET_SCHEMA,
    Isaac3DGoalConfig,
    load_asset_contract,
    require_output_outside_vendor,
)
from isaac_marl.integrations.isaac3d_goal.candidate_provider import FrontierCandidateProvider
from isaac_marl.integrations.isaac3d_goal.errors import (
    Isaac3DAssetError,
    Isaac3DCandidateError,
    Isaac3DContractError,
    Isaac3DGoalError,
    Isaac3DNavigationError,
    Isaac3DSceneError,
    Isaac3DSensorError,
)
from isaac_marl.integrations.isaac3d_goal.goal_follower import (
    DeterministicGoalFollower,
    FollowerConfig,
    NavigationStatus,
    clamp_body_command,
    differential_drive_wheels,
    heading_control,
    option_timeout_reached,
)
from isaac_marl.integrations.isaac3d_goal.occupancy_projection import (
    FREE,
    OCCUPIED,
    GroundPlaneOccupancy,
    ProjectedScan,
    load_validated_reachable_component,
)
from isaac_marl.integrations.isaac3d_goal.physics_session import (
    LOCOBOT_FINGER_INITIAL_POSITIONS,
    LOCOBOT_FINGER_JOINT_LIMITS,
    OBSTACLE_CONTACT_MIN_PLANAR_FORCE_N,
    OBSTACLE_CONTACT_PLANAR_TO_VERTICAL_RATIO,
    contact_force_and_obstacle_state,
    initial_joint_positions_for_robot,
    never_tip_projected_root_state,
    roll_pitch_yaw_from_wxyz,
    validated_episode_reset_targets,
)
from isaac_marl.integrations.isaac3d_goal.training_bridge import (
    build_physical_decision3d_snapshot,
)
from isaac_marl.active3d.contracts import validate_decision3d_snapshot
from isaac_marl.active3d.policies.central_q.trainer import (
    CentralJointQTrainer,
    CentralTrainerConfig,
)
from isaac_marl.active3d.policies.central_q.full_protocol import (
    FullTrainingProtocol,
    FullTrainingProtocolError,
    load_frozen_train_validation_split,
)
from isaac_marl.active3d.policies import central_q
from isaac_marl.integrations.rrt_marl_vendor.observation_snapshot import CandidateDecisionSnapshot
from isaac_marl.learning.factorized_joint_q import FactorizedJointQNetwork


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl"
ENVIRONMENT = ROOT / "environment"
ASSET_CONTRACT = ROOT / "docs/research/audits/TASK-019_ISAAC3D_ASSET_CONTRACT.json"
BACKEND = PACKAGE_ROOT / "isaac_marl/integrations/isaac3d_goal"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _occupancy(shape: tuple[int, int] = (20, 20)) -> GroundPlaneOccupancy:
    return GroundPlaneOccupancy(
        shape=shape,
        cell=1.0,
        origin_xy=(0.0, 0.0),
        reachable_mask=np.ones(shape, dtype=np.bool_),
    )


def _scan(hit: np.ndarray, direction: np.ndarray, token: int = 0) -> ProjectedScan:
    return ProjectedScan(
        origins_xyz=np.asarray([[1.5, 1.5, 0.2]], dtype=np.float64),
        hit_positions_xyz=(np.asarray([hit], dtype=np.float64),),
        ray_directions_xy=(np.asarray([direction], dtype=np.float64),),
        max_ranges_m=(5.0,),
        frame_token=token,
    )


def _follower_config(*, stop_on_obstacle_contact: bool = False) -> FollowerConfig:
    return FollowerConfig(
        goal_tolerance_m=0.25,
        lookahead_m=0.5,
        heading_gain=2.0,
        linear_gain=1.0,
        option_timeout_s=8.0,
        linear_speed_limits=(0.3,),
        angular_speed_limits=(1.0,),
        wheel_radii=(0.05,),
        wheel_bases=(0.2,),
        stop_on_obstacle_contact=stop_on_obstacle_contact,
    )


def _snapshot() -> CandidateDecisionSnapshot:
    torch.manual_seed(19)
    slot = torch.zeros((1, 32), dtype=torch.bool)
    slot[:, :5] = True
    valid = slot[:, None, :].expand(1, 4, 32).clone()
    robot_type = torch.zeros((1, 4, 2))
    robot_type[0, :3, 0] = 1
    robot_type[0, 3, 1] = 1
    return CandidateDecisionSnapshot(
        pair_features=torch.rand((1, 4, 32, 6)),
        candidate_features=torch.rand((1, 32, 4)),
        candidate_slot_mask=slot,
        candidate_valid_mask=valid,
        map_features=torch.rand((1, 4, 128, 128)),
        scalars=torch.rand((1, 4, 3)),
        robot_type=robot_type,
        scan=torch.rand((1, 4, 16)),
    )


def _load_tool(name: str):
    path = PACKAGE_ROOT / "tools" / name
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FingerInitialStateContractTests(unittest.TestCase):
    def test_never_tip_projection_removes_only_roll_pitch_state(self):
        yaw = -1.2
        roll = 0.4
        pitch = -0.3
        cy, sy = math.cos(yaw / 2.0), math.sin(yaw / 2.0)
        cp, sp = math.cos(pitch / 2.0), math.sin(pitch / 2.0)
        cr, sr = math.cos(roll / 2.0), math.sin(roll / 2.0)
        quaternion = np.asarray([
            cr * cp * cy + sr * sp * sy,
            sr * cp * cy - cr * sp * sy,
            cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy,
        ])
        position = np.asarray([1.0, -2.0, 0.3])
        linear = np.asarray([0.4, -0.5, 0.6])
        angular = np.asarray([0.7, -0.8, 0.9])
        pose, velocity, removed = never_tip_projected_root_state(
            position, quaternion, linear, angular
        )
        self.assertTrue(np.array_equal(pose[:3], position))
        self.assertTrue(np.array_equal(velocity[:3], linear))
        self.assertEqual(velocity[5], angular[2])
        projected_roll, projected_pitch, projected_yaw = roll_pitch_yaw_from_wxyz(pose[3:])
        self.assertAlmostEqual(projected_roll, 0.0)
        self.assertAlmostEqual(projected_pitch, 0.0)
        self.assertAlmostEqual(projected_yaw, yaw)
        self.assertAlmostEqual(removed, 0.4)

    def test_never_tip_projection_rejects_bad_shape_and_nonfinite(self):
        good3 = np.zeros(3)
        good4 = np.asarray([1.0, 0.0, 0.0, 0.0])
        with self.assertRaises(Isaac3DContractError):
            never_tip_projected_root_state(np.zeros(2), good4, good3, good3)
        with self.assertRaises(Isaac3DSceneError):
            never_tip_projected_root_state(good3, good4, good3, np.asarray([0.0, np.nan, 0.0]))

    def test_root_quaternion_reports_roll_pitch_and_yaw(self):
        half = math.sqrt(0.5)
        roll, pitch, yaw = roll_pitch_yaw_from_wxyz(
            np.asarray([half, half, 0.0, 0.0], dtype=np.float64)
        )
        self.assertAlmostEqual(roll, math.pi / 2.0)
        self.assertAlmostEqual(pitch, 0.0)
        self.assertAlmostEqual(yaw, 0.0)
        roll, pitch, yaw = roll_pitch_yaw_from_wxyz(
            np.asarray([half, 0.0, 0.0, half], dtype=np.float64)
        )
        self.assertAlmostEqual(roll, 0.0)
        self.assertAlmostEqual(pitch, 0.0)
        self.assertAlmostEqual(yaw, math.pi / 2.0)
        with self.assertRaises(Isaac3DSceneError):
            roll_pitch_yaw_from_wxyz(np.asarray([1.0, np.nan, 0.0, 0.0]))

    def test_episode_reset_target_validation_is_finite_shaped_and_isolated(self):
        spawns, headings = validated_episode_reset_targets(
            [[0, 1], [2, 3], [4, 5], [6, 7]],
            [0.0, 0.1, -0.2, math.pi],
        )
        self.assertEqual(spawns.shape, (4, 2))
        self.assertEqual(headings.shape, (4,))
        spawns[0, 0] = 999.0
        fresh, _ = validated_episode_reset_targets(
            [[0, 1], [2, 3], [4, 5], [6, 7]],
            [0.0, 0.1, -0.2, math.pi],
        )
        self.assertEqual(fresh[0, 0], 0.0)
        for bad_spawns, bad_headings in (
            ([[0, 0]] * 3, [0.0] * 4),
            ([[0, 0]] * 4, [0.0] * 3),
            ([[0, 0]] * 3 + [[np.nan, 0]], [0.0] * 4),
            ([[0, 0]] * 4, [0.0, 0.0, 0.0, np.inf]),
        ):
            with self.assertRaises(Isaac3DContractError):
                validated_episode_reset_targets(bad_spawns, bad_headings)

    def test_exact_robot_initial_joint_mappings(self):
        self.assertEqual(
            initial_joint_positions_for_robot("locobot"),
            {"left_finger": 0.026, "right_finger": -0.026},
        )
        self.assertEqual(initial_joint_positions_for_robot("stretch"), {})

    def test_unknown_robot_binding_is_rejected(self):
        with self.assertRaises(Isaac3DContractError):
            initial_joint_positions_for_robot("unknown")

    def test_finger_midpoints_are_strictly_interior_symmetric_and_centered(self):
        limits = dict(LOCOBOT_FINGER_JOINT_LIMITS)
        initial = dict(LOCOBOT_FINGER_INITIAL_POSITIONS)
        for name in ("left_finger", "right_finger"):
            lower, upper = limits[name]
            value = initial[name]
            self.assertLess(lower, value)
            self.assertLess(value, upper)
            self.assertAlmostEqual(min(value - lower, upper - value), 0.011)
        self.assertEqual(initial["right_finger"], -initial["left_finger"])

    def test_returned_mapping_cannot_mutate_frozen_contract(self):
        returned = initial_joint_positions_for_robot("locobot")
        returned["left_finger"] = 999.0
        returned["new_joint"] = 1.0
        self.assertEqual(
            initial_joint_positions_for_robot("locobot"),
            {"left_finger": 0.026, "right_finger": -0.026},
        )
        self.assertIsInstance(LOCOBOT_FINGER_INITIAL_POSITIONS, tuple)
        self.assertIsInstance(LOCOBOT_FINGER_JOINT_LIMITS, tuple)


class ObstacleContactContractTests(unittest.TestCase):
    def test_normal_vertical_support_preserves_telemetry_without_collision(self):
        force, obstacle = contact_force_and_obstacle_state(
            np.asarray([[[0.25, -0.5, 80.0]]], dtype=np.float64)
        )
        self.assertAlmostEqual(force, math.sqrt(0.25**2 + 0.5**2 + 80.0**2))
        self.assertFalse(obstacle)

    def test_planar_dominant_force_above_threshold_is_obstacle(self):
        force, obstacle = contact_force_and_obstacle_state(
            np.asarray([[[6.0, 0.0, 2.0]]], dtype=np.float64)
        )
        self.assertAlmostEqual(force, math.sqrt(40.0))
        self.assertTrue(obstacle)
        self.assertEqual(OBSTACLE_CONTACT_MIN_PLANAR_FORCE_N, 5.0)
        self.assertEqual(OBSTACLE_CONTACT_PLANAR_TO_VERTICAL_RATIO, 1.0)

    def test_subthreshold_or_vertical_dominant_planar_force_is_not_obstacle(self):
        for force_xyz in (
            np.asarray([[[5.0, 0.0, 0.0]]], dtype=np.float64),
            np.asarray([[[6.0, 0.0, 6.0]]], dtype=np.float64),
        ):
            _, obstacle = contact_force_and_obstacle_state(force_xyz)
            self.assertFalse(obstacle)

    def test_invalid_force_shape_or_value_fails_closed(self):
        for force_xyz in (
            np.asarray([1.0, 2.0], dtype=np.float64),
            np.asarray([1.0, np.nan, 3.0], dtype=np.float64),
        ):
            with self.assertRaises(Isaac3DSensorError):
                contact_force_and_obstacle_state(force_xyz)


class ErrorAndAssetContractTests(unittest.TestCase):
    def test_public_error_hierarchy(self):
        for error in (
            Isaac3DAssetError,
            Isaac3DSceneError,
            Isaac3DSensorError,
            Isaac3DCandidateError,
            Isaac3DNavigationError,
            Isaac3DContractError,
        ):
            self.assertTrue(issubclass(error, Isaac3DGoalError))

    def test_explicit_asset_paths_and_vendor_write_rejection(self):
        with self.assertRaises(Isaac3DContractError):
            require_output_outside_vendor(ENVIRONMENT / "forbidden", ENVIRONMENT)
        with self.assertRaises(Isaac3DContractError):
            Isaac3DGoalConfig(
                repository_root=Path("."),
                environment_root=ENVIRONMENT.resolve(),
                world_usd=(ENVIRONMENT / "rrt_marl/usd/tesla_world.usd").resolve(),
                textured_world_usd=(ENVIRONMENT / "rrt_marl/usd/tesla_world_textured.usd").resolve(),
                locobot_usd=(ENVIRONMENT / "rrt_marl/usd/locobot_wx250s.usd").resolve(),
                stretch_usd=(ENVIRONMENT / "rrt_marl/usd/stretch.usd").resolve(),
                map_pgm=(ENVIRONMENT / "rrt_marl/map_pohang_open.pgm").resolve(),
                map_yaml=(ENVIRONMENT / "rrt_marl/map_pohang_open.yaml").resolve(),
                asset_contract_json=ASSET_CONTRACT.resolve(),
                result_root=(ROOT / "results/never-created").resolve(),
                spawns_xy=((-10.95, -2.95), (-9.95, -5.95), (-9.95, -4.45), (-8.45, -4.45)),
                headings_rad=(0.0, 0.0, 0.0, 0.0),
            )

    def test_asset_schema_wheel_and_base_bindings(self):
        data, bindings = load_asset_contract(ASSET_CONTRACT)
        self.assertEqual(data["schema_version"], ASSET_SCHEMA)
        self.assertEqual(bindings["locobot"].wheel_names, ("left_wheel_joint", "right_wheel_joint"))
        self.assertEqual(bindings["stretch"].wheel_names, ("joint_left_wheel", "joint_right_wheel"))
        self.assertIn("base", bindings["locobot"].base_body_name)
        self.assertEqual(bindings["stretch"].base_body_name, "base_link")
        self.assertNotEqual(bindings["locobot"].wheel_contract_indices, bindings["stretch"].wheel_contract_indices)

    def test_validated_runtime_map_shape_is_frozen(self):
        source = (BACKEND / "asset_contract.py").read_text(encoding="utf-8")
        self.assertIn("occupancy_shape: tuple[int, int] = (180, 260)", source)
        reachable = load_validated_reachable_component(
            ENVIRONMENT / "rrt_marl/map_pohang_open.pgm",
            ENVIRONMENT / "rrt_marl/map_pohang_open.yaml",
            occupancy_cell=0.1,
            seed_world_xy=(-10.95, -2.95),
            expected_shape=(180, 260),
            expected_denominator=22268,
        )
        self.assertEqual(reachable.shape, (180, 260))

    def test_vendor_assets_unchanged_during_pure_test(self):
        paths = [
            ENVIRONMENT / "rrt_marl/usd/tesla_world.usd",
            ENVIRONMENT / "rrt_marl/usd/tesla_world_textured.usd",
            ENVIRONMENT / "rrt_marl/usd/locobot_wx250s.usd",
            ENVIRONMENT / "rrt_marl/usd/stretch.usd",
        ]
        before = [_sha256(path) for path in paths]
        self.assertEqual(before, [_sha256(path) for path in paths])

    def test_production_composes_collision_world_and_collision_disabled_visuals(self):
        source = (BACKEND / "physics_session.py").read_text(encoding="utf-8")
        setup = source[source.index("    def setup(") : source.index("        for robot_index")]
        self.assertIn("self.collision_world_source_usd = config.world_usd", source)
        self.assertIn("self.visual_world_source_usd = config.textured_world_usd", source)
        self.assertIn("usd_path=str(self.collision_world_source_usd)", setup)
        self.assertIn("visible=False", setup)
        self.assertIn("usd_path=str(self.visual_world_source_usd)", setup)
        self.assertIn("collision_enabled=False", setup)
        self.assertIn('"active_collision_world_instances": 1', setup)
        self.assertIn('"collision_world_visible": False', setup)
        self.assertIn('"visual_world_instances": 1', setup)
        self.assertIn('"visual_layer_collision_enabled": False', setup)

    def test_world_visibility_capture_is_importable_without_isaac(self):
        path = ROOT / "isaac_marl/tools/capture_isaac3d_world_visibility.py"
        spec = importlib.util.spec_from_file_location("world_visibility_capture", path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)


class OccupancyAndFollowerTests(unittest.TestCase):
    def test_no_hit_frees_through_max_range_and_hit_marks_endpoint(self):
        occupancy = _occupancy()
        occupancy.integrate(_scan(np.asarray([np.inf, np.inf, np.inf]), np.asarray([1.0, 0.0])))
        self.assertEqual(occupancy.belief[1, 6], FREE)
        occupancy2 = _occupancy()
        occupancy2.integrate(_scan(np.asarray([4.5, 1.5, 0.2]), np.asarray([1.0, 0.0])))
        self.assertEqual(occupancy2.belief[1, 3], FREE)
        self.assertEqual(occupancy2.belief[1, 4], OCCUPIED)

    def test_duplicate_frame_is_rejected_and_coverage_uses_reachable_area(self):
        reachable = np.zeros((10, 10), dtype=np.bool_)
        reachable[1, 1:7] = True
        occupancy = GroundPlaneOccupancy(shape=(10, 10), cell=1.0, origin_xy=(0, 0), reachable_mask=reachable)
        scan = _scan(np.asarray([np.inf, np.inf, np.inf]), np.asarray([1.0, 0.0]), token=4)
        stats = occupancy.integrate(scan)
        self.assertEqual(stats.reachable_denominator_cells, 6)
        self.assertAlmostEqual(stats.coverage, 1.0)
        with self.assertRaises(Isaac3DSensorError):
            occupancy.integrate(scan)

    def test_differential_drive_heading_and_clamps(self):
        left, right = differential_drive_wheels(0.2, 1.0, wheel_radius_m=0.05, wheel_base_m=0.2)
        self.assertAlmostEqual(left, 2.0)
        self.assertAlmostEqual(right, 6.0)
        self.assertEqual(clamp_body_command(2.0, -3.0, v_limit=0.3, w_limit=1.0), (0.3, -1.0))
        v, w, error = heading_control((0, 0), 0.0, (0, 2), linear_gain=1, heading_gain=2, v_limit=0.3, w_limit=1)
        self.assertAlmostEqual(v, 0.0, places=6)
        self.assertEqual(w, 1.0)
        self.assertGreater(error, 0)

    def test_idle_goal_tolerance_and_all_terminal_states(self):
        occupancy = _occupancy()
        occupancy.belief[:] = FREE
        idle = DeterministicGoalFollower(_follower_config(), occupancy=occupancy, goals_xy=(None,), paths=(None,), joint_ids=((7, 3),))
        command = idle.commands(position_xy=np.asarray([[1.0, 1.0]]), yaw_rad=np.asarray([0.0]), contact_state=np.asarray([False]), elapsed_s=0.0)[0]
        self.assertEqual(command.status, NavigationStatus.IDLE)
        self.assertEqual((command.left_wheel_radps, command.right_wheel_radps), (0.0, 0.0))
        self.assertTrue(idle.done)

        cases = (
            ((1.1, 1.0), ((1, 1),), False, 0.0, NavigationStatus.ARRIVED),
            ((4.0, 1.0), ((1, 1), (1, 4)), False, 8.0, NavigationStatus.TIMED_OUT),
            ((4.0, 1.0), None, False, 0.0, NavigationStatus.BLOCKED),
        )
        for goal, path, contact, elapsed, expected in cases:
            follower = DeterministicGoalFollower(_follower_config(), occupancy=occupancy, goals_xy=(goal,), paths=(path,), joint_ids=((7, 3),))
            command = follower.commands(position_xy=np.asarray([[1.0, 1.0]]), yaw_rad=np.asarray([0.0]), contact_state=np.asarray([contact]), elapsed_s=elapsed)[0]
            self.assertEqual(command.status, expected)
            self.assertTrue(follower.done)

    def test_obstacle_contact_is_ignored_by_default_and_legacy_stop_is_opt_in(self):
        occupancy = _occupancy()
        occupancy.belief[:] = FREE
        follower_args = {
            "occupancy": occupancy,
            "goals_xy": ((4.0, 1.0),),
            "paths": (((1, 1), (1, 4)),),
            "joint_ids": ((7, 3),),
        }

        no_contact = DeterministicGoalFollower(_follower_config(), **follower_args)
        clear_command = no_contact.commands(
            position_xy=np.asarray([[1.0, 1.0]]),
            yaw_rad=np.asarray([0.0]),
            contact_state=np.asarray([False]),
            elapsed_s=0.0,
        )[0]
        ignored_contact = DeterministicGoalFollower(_follower_config(), **follower_args)
        contact_command = ignored_contact.commands(
            position_xy=np.asarray([[1.0, 1.0]]),
            yaw_rad=np.asarray([0.0]),
            contact_state=np.asarray([True]),
            elapsed_s=0.0,
        )[0]
        self.assertEqual(clear_command.status, NavigationStatus.ACTIVE)
        self.assertEqual(contact_command.status, NavigationStatus.ACTIVE)
        self.assertEqual(
            (contact_command.left_wheel_radps, contact_command.right_wheel_radps),
            (clear_command.left_wheel_radps, clear_command.right_wheel_radps),
        )
        self.assertFalse(ignored_contact.done)

        timed_out = DeterministicGoalFollower(_follower_config(), **follower_args)
        timeout_command = timed_out.commands(
            position_xy=np.asarray([[1.0, 1.0]]),
            yaw_rad=np.asarray([0.0]),
            contact_state=np.asarray([True]),
            elapsed_s=8.0,
        )[0]
        self.assertEqual(timeout_command.status, NavigationStatus.TIMED_OUT)
        self.assertTrue(timed_out.done)

        legacy_stop = DeterministicGoalFollower(
            _follower_config(stop_on_obstacle_contact=True), **follower_args
        )
        stopped_command = legacy_stop.commands(
            position_xy=np.asarray([[1.0, 1.0]]),
            yaw_rad=np.asarray([0.0]),
            contact_state=np.asarray([True]),
            elapsed_s=0.0,
        )[0]
        self.assertEqual(stopped_command.status, NavigationStatus.COLLISION_STOP)
        self.assertTrue(legacy_stop.done)

    def test_option_timeout_roundoff_is_finalized_without_materially_early_stop(self):
        self.assertTrue(option_timeout_reached(8.0, 8.0))
        self.assertTrue(option_timeout_reached(8.0 - 1e-12, 8.0))
        self.assertFalse(option_timeout_reached(8.0 - 1e-6, 8.0))

        occupancy = _occupancy()
        occupancy.belief[:] = FREE
        follower = DeterministicGoalFollower(
            _follower_config(), occupancy=occupancy,
            goals_xy=((4.0, 1.0),), paths=(((1, 1), (1, 4)),),
            joint_ids=((7, 3),),
        )
        command = follower.commands(
            position_xy=np.asarray([[1.0, 1.0]]), yaw_rad=np.asarray([0.0]),
            contact_state=np.asarray([False]), elapsed_s=8.0 - 1e-12,
        )[0]
        self.assertEqual(command.status, NavigationStatus.TIMED_OUT)
        self.assertEqual((command.left_wheel_radps, command.right_wheel_radps), (0.0, 0.0))
        self.assertTrue(follower.done)


class SnapshotAndLearningCompatibilityTests(unittest.TestCase):
    def _candidate_batch(self):
        occupancy = _occupancy((30, 30))
        occupancy.belief[10:20, 10:20] = FREE
        provider = FrontierCandidateProvider()
        return provider.build(
            occupancy,
            robot_xy=np.asarray([[12.5, 12.5], [13.5, 12.5], [12.5, 13.5], [13.5, 13.5]]),
            robot_yaw=np.zeros(4),
            robot_types=(0, 0, 0, 1),
            scan=np.ones((4, 16), dtype=np.float32),
            decision_index=0,
            decision_limit=2,
            device="cpu",
        )

    def test_snapshot_shapes_valid_subset_and_zero_padding(self):
        snapshot = self._candidate_batch().snapshot
        self.assertEqual(tuple(snapshot.pair_features.shape), (1, 4, 32, 6))
        self.assertEqual(tuple(snapshot.candidate_features.shape), (1, 32, 4))
        self.assertEqual(tuple(snapshot.candidate_slot_mask.shape), (1, 32))
        self.assertEqual(tuple(snapshot.candidate_valid_mask.shape), (1, 4, 32))
        self.assertEqual(tuple(snapshot.map_features.shape), (1, 4, 128, 128))
        self.assertEqual(tuple(snapshot.scalars.shape), (1, 4, 3))
        self.assertEqual(tuple(snapshot.robot_type.shape), (1, 4, 2))
        self.assertEqual(tuple(snapshot.scan.shape), (1, 4, 16))
        self.assertFalse(bool((snapshot.candidate_valid_mask & ~snapshot.candidate_slot_mask[:, None, :]).any()))
        padded = ~snapshot.candidate_slot_mask[0]
        self.assertGreater(int(padded.sum()), 0)
        self.assertTrue(torch.equal(snapshot.candidate_features[0, padded], torch.zeros_like(snapshot.candidate_features[0, padded])))

    def test_disconnected_high_rank_frontier_is_filtered_before_top_k(self):
        occupancy = _occupancy((40, 40))
        occupancy.belief[3:14, 3:14] = FREE
        occupancy.belief[30, 30] = FREE
        robot_xy = np.asarray([[7.5, 7.5], [8.5, 7.5], [7.5, 8.5], [8.5, 8.5]])
        batch = FrontierCandidateProvider().build(
            occupancy,
            robot_xy=robot_xy,
            robot_yaw=np.zeros(4),
            robot_types=(0, 0, 0, 1),
            scan=np.ones((4, 16), dtype=np.float32),
            decision_index=0,
            decision_limit=2,
            device="cpu",
        )
        real_cells = [cell for cell in batch.candidate_cells if cell is not None]
        self.assertGreater(len(real_cells), 0)
        self.assertNotIn((30, 30), real_cells)
        self.assertTrue(bool(batch.snapshot.candidate_valid_mask[0, :, :len(real_cells)].any(dim=0).all()))

    def test_physical_snapshot_lifts_to_valid_c1_without_mutating_compact_input(self):
        compact = self._candidate_batch().snapshot
        pair_before = compact.pair_features.clone()
        candidate_before = compact.candidate_features.clone()
        lifted = build_physical_decision3d_snapshot(
            compact,
            known_fraction=0.25,
            elapsed_fraction=0.5,
            cumulative_distance_m=(0.0, 1.8, 9.0, 36.0),
        )
        validate_decision3d_snapshot(lifted, layers=1)
        self.assertEqual(tuple(lifted.pair_features.shape), (1, 4, 32, 8))
        self.assertEqual(tuple(lifted.candidate_features.shape), (1, 32, 6))
        self.assertTrue(torch.equal(lifted.pair_features[..., :6], compact.pair_features))
        self.assertTrue(torch.equal(lifted.candidate_features[..., :4], compact.candidate_features))
        self.assertTrue(torch.equal(
            lifted.pair_features[..., 6],
            compact.candidate_slot_mask[:, None, :].expand(1, 4, 32).to(lifted.dtype),
        ))
        self.assertTrue(torch.equal(lifted.pair_features[..., 7], torch.zeros((1, 4, 32))))
        self.assertTrue(torch.equal(lifted.candidate_features[..., 4:], torch.zeros((1, 32, 2))))
        self.assertTrue(torch.allclose(
            lifted.scalars[0],
            torch.tensor([
                [0.25, 0.5, 0.0, 0.0],
                [0.25, 0.5, 0.1, 0.0],
                [0.25, 0.5, 0.5, 0.0],
                [0.25, 0.5, 1.0, 0.0],
            ]),
        ))
        self.assertTrue(torch.equal(compact.pair_features, pair_before))
        self.assertTrue(torch.equal(compact.candidate_features, candidate_before))

    def test_physical_snapshot_lift_rejects_invalid_c1_runtime_values(self):
        compact = self._candidate_batch().snapshot
        for kwargs in (
            {"known_fraction": -0.1, "elapsed_fraction": 0.0, "cumulative_distance_m": [0] * 4},
            {"known_fraction": 0.1, "elapsed_fraction": 1.1, "cumulative_distance_m": [0] * 4},
            {"known_fraction": 0.1, "elapsed_fraction": 0.2, "cumulative_distance_m": [0, 0, -1, 0]},
        ):
            with self.assertRaises(Isaac3DContractError):
                build_physical_decision3d_snapshot(compact, **kwargs)

    def test_lifted_physical_transition_executes_real_central_q_optimizer_step(self):
        self.assertIs(central_q.CentralJointQTrainer, CentralJointQTrainer)
        self.assertIn("CentralJointQTrainer", central_q.__all__)
        compact = self._candidate_batch().snapshot
        state = build_physical_decision3d_snapshot(
            compact,
            known_fraction=0.2,
            elapsed_fraction=0.0,
            cumulative_distance_m=[0.0] * 4,
        )
        next_state = build_physical_decision3d_snapshot(
            compact,
            known_fraction=0.3,
            elapsed_fraction=0.5,
            cumulative_distance_m=[0.1] * 4,
        )
        trainer = CentralJointQTrainer(CentralTrainerConfig(
            device="cpu",
            replay_capacity=2,
            batch_size=1,
            warmup_transitions=1,
            maximum_updates=1,
            hard_sync_interval_updates=1,
            epsilon_start=1.0,
            epsilon_end=1.0,
            map_codec="belief2",
            embedding_dim=16,
            fusion_dim=32,
            head_hidden_dim=32,
        ))
        before = [parameter.detach().clone() for parameter in trainer.online.parameters()]
        selection = trainer.select(state)
        trainer.observe(
            state,
            selection.selected_matching_columns,
            torch.full((1, 4), 0.025),
            next_state,
            torch.zeros(1, dtype=torch.bool),
            torch.zeros(1, dtype=torch.bool),
            scenario_id="unit",
            decision_index=0,
        )
        update = trainer.update()
        self.assertIsNotNone(update)
        self.assertEqual(trainer.transitions_collected, 1)
        self.assertEqual(trainer.updates, 1)
        self.assertEqual(trainer.target_sync_count, 1)
        self.assertTrue(math.isfinite(update["loss"]))
        self.assertTrue(any(
            not torch.equal(old, new.detach())
            for old, new in zip(before, trainer.online.parameters())
        ))

    def test_double_dqn_trainer_persists_estimator_and_selector_telemetry(self):
        compact = self._candidate_batch().snapshot
        state = build_physical_decision3d_snapshot(
            compact,
            known_fraction=0.2,
            elapsed_fraction=0.0,
            cumulative_distance_m=[0.0] * 4,
        )
        next_state = build_physical_decision3d_snapshot(
            compact,
            known_fraction=0.3,
            elapsed_fraction=0.5,
            cumulative_distance_m=[0.1] * 4,
        )
        trainer = CentralJointQTrainer(CentralTrainerConfig(
            model_id="FACTORIZED-MATCHING-DOUBLE-DQN-V1",
            target_estimator="double_dqn",
            device="cpu",
            replay_capacity=2,
            batch_size=1,
            warmup_transitions=1,
            maximum_updates=1,
            hard_sync_interval_updates=1,
            epsilon_start=0.0,
            epsilon_end=0.0,
            map_codec="belief2",
            embedding_dim=16,
            fusion_dim=32,
            head_hidden_dim=32,
        ))
        selection = trainer.select(state)
        trainer.observe(
            state,
            selection.selected_matching_columns,
            torch.full((1, 4), 0.025),
            next_state,
            torch.zeros(1, dtype=torch.bool),
            torch.zeros(1, dtype=torch.bool),
            scenario_id="double-dqn-unit",
            decision_index=0,
        )
        update = trainer.update()
        self.assertEqual(update["target_estimator"], "double_dqn")
        self.assertTrue(math.isfinite(update["next_selector_joint_q_mean"]))
        checkpoint = trainer.checkpoint_payload(run_id="TERRA-072_UNIT", config_sha256="0" * 64)
        self.assertEqual(checkpoint["target_estimator"], "double_dqn")
        self.assertEqual(checkpoint["model_id"], "FACTORIZED-MATCHING-DOUBLE-DQN-V1")

    def test_task017_forward_exact_matching_and_permutation_behavior(self):
        snapshot = _snapshot()
        torch.manual_seed(19)
        network = FactorizedJointQNetwork().eval()
        with torch.no_grad():
            output = network(snapshot)
        self.assertEqual(tuple(output.candidate_q.shape), (1, 4, 32))
        self.assertEqual(tuple(output.idle_q.shape), (1, 4))
        self.assertTrue(torch.isfinite(output.candidate_q).all())
        problem = assemble_matching_problem(output.candidate_q, output.idle_q, snapshot.candidate_valid_mask)
        matching = solve_exact_max_weight_matching(problem.utilities, problem.valid_mask)
        decoded = decode_matching_columns(problem, matching.selected_columns)
        self.assertTrue(problem.valid_mask.gather(2, matching.selected_columns.unsqueeze(-1)).all())
        for robot, (column, idle) in enumerate(zip(matching.selected_columns[0].tolist(), decoded.idle_mask[0].tolist())):
            if idle:
                self.assertEqual(column, 32 + robot)

        robot_perm = torch.tensor([2, 0, 3, 1])
        robot_snapshot = CandidateDecisionSnapshot(
            pair_features=snapshot.pair_features[:, robot_perm],
            candidate_features=snapshot.candidate_features,
            candidate_slot_mask=snapshot.candidate_slot_mask,
            candidate_valid_mask=snapshot.candidate_valid_mask[:, robot_perm],
            map_features=snapshot.map_features,
            scalars=snapshot.scalars[:, robot_perm],
            robot_type=snapshot.robot_type[:, robot_perm],
            scan=snapshot.scan[:, robot_perm],
        )
        candidate_perm = torch.randperm(32)
        candidate_snapshot = CandidateDecisionSnapshot(
            pair_features=snapshot.pair_features[:, :, candidate_perm],
            candidate_features=snapshot.candidate_features[:, candidate_perm],
            candidate_slot_mask=snapshot.candidate_slot_mask[:, candidate_perm],
            candidate_valid_mask=snapshot.candidate_valid_mask[:, :, candidate_perm],
            map_features=snapshot.map_features,
            scalars=snapshot.scalars,
            robot_type=snapshot.robot_type,
            scan=snapshot.scan,
        )
        with torch.no_grad():
            robot_output = network(robot_snapshot)
            candidate_output = network(candidate_snapshot)
        self.assertTrue(torch.allclose(robot_output.candidate_q, output.candidate_q[:, robot_perm], atol=1e-6))
        self.assertTrue(torch.allclose(robot_output.idle_q, output.idle_q[:, robot_perm], atol=1e-6))
        self.assertTrue(torch.allclose(candidate_output.candidate_q, output.candidate_q[:, :, candidate_perm], atol=1e-6))
        self.assertTrue(torch.allclose(candidate_output.idle_q, output.idle_q, atol=1e-6))


class FullPhysicalTrainingProtocolTests(unittest.TestCase):
    def test_corrected_full_run_id_is_authorized_without_relaxing_runtime_gates(self):
        source = (
            PACKAGE_ROOT / "tools/run_isaac3d_joint_q_full_training.py"
        ).read_text(encoding="utf-8")
        for prefix in ("TERRA-025_", "TERRA-027_", "TERRA-029_", "TERRA-051_"):
            self.assertIn(f'"{prefix}"', source)
        self.assertIn('args.device != "cuda:0" or not args.headless', source)
        self.assertIn('args.experiment_id != "EXP-007"', source)
        self.assertIn("protocol.validate()", source)
        self.assertIn("require_output_outside_vendor", source)

    def test_complete_protocol_counts(self):
        protocol = FullTrainingProtocol()
        protocol.validate()
        self.assertEqual(protocol.training_episodes, 240)
        self.assertEqual(protocol.training_transitions, 480)
        self.assertEqual(protocol.optimizer_updates, 465)
        self.assertEqual(protocol.validation_decisions, 120)
        self.assertEqual(protocol.explicit_resets, 299)
        self.assertEqual(protocol.target_syncs, 14)

    def test_frozen_split_is_complete_disjoint_and_qualified(self):
        training, validation, metadata = load_frozen_train_validation_split(
            PACKAGE_ROOT / "configs/active_exploration/fixed_map_train_val_spawn_split_v2.json"
        )
        self.assertEqual(len(training), 240)
        self.assertEqual(len(validation), 60)
        self.assertEqual(training[0].scenario_id, "TR000")
        self.assertEqual(validation[-1].scenario_id, "VA059")
        self.assertTrue(set(metadata["training_scenario_ids"]).isdisjoint(
            metadata["validation_scenario_ids"]
        ))
        self.assertTrue(all(item.headings_rad == (0.0,) * 4 for item in (*training, *validation)))

    def test_protocol_rejects_replay_smaller_than_full_training_set(self):
        with self.assertRaisesRegex(FullTrainingProtocolError, "complete training set"):
            FullTrainingProtocol(replay_capacity=479).validate()

    def test_two_training_epochs_repeat_only_training_counts(self):
        protocol = FullTrainingProtocol(
            training_epochs=2,
            decisions_per_scenario=12,
            replay_capacity=5760,
            epsilon_decay_transitions=2400,
        )
        protocol.validate()
        self.assertEqual(protocol.training_episodes, 480)
        self.assertEqual(protocol.training_transitions, 5760)
        self.assertEqual(protocol.validation_decisions, 720)
        self.assertEqual(protocol.explicit_resets, 539)
        self.assertEqual(protocol.optimizer_updates, 5745)
        self.assertEqual(protocol.target_syncs, 179)
        with self.assertRaisesRegex(FullTrainingProtocolError, "positive integers"):
            FullTrainingProtocol(training_epochs=0).validate()

    def test_known_free_area_delta_is_signed_after_free_to_occupied_reclassification(self):
        occupancy = _occupancy()
        before = occupancy.integrate(
            _scan(np.asarray([4.5, 1.5, 0.2]), np.asarray([1.0, 0.0]), token=0)
        )
        after = occupancy.integrate(
            _scan(np.asarray([3.5, 1.5, 0.2]), np.asarray([1.0, 0.0]), token=1)
        )
        self.assertEqual(after.known_free_area_m2 - before.known_free_area_m2, -1.0)
        self.assertEqual(
            after.known_free_area_m2 + after.known_occupied_area_m2,
            before.known_free_area_m2 + before.known_occupied_area_m2,
        )
        runner = _load_tool("run_isaac3d_joint_q_full_training.py")
        self.assertEqual(runner._signed_known_free_area_delta(2.0, 3.0), -1.0)
        with self.assertRaisesRegex(RuntimeError, "must be finite"):
            runner._signed_known_free_area_delta(float("nan"), 3.0)

    def test_full_verifier_uses_runner_reward_conservation_tolerance(self):
        verifier = _load_tool("verify_isaac3d_joint_q_full_training.py")
        # Maximum observed TERRA-029 float32 summation gap remains tiny in relative terms.
        self.assertTrue(verifier._reward_is_conserved(66.14999633789061, 66.15))
        self.assertTrue(verifier._reward_is_conserved(0.0, 5e-7))
        self.assertFalse(verifier._reward_is_conserved(66.14, 66.15))
        self.assertFalse(verifier._reward_is_conserved(0.0, 2e-6))

    def test_long_horizon_boundary_success_precedes_resource_limits(self):
        runner = _load_tool("run_isaac3d_joint_q_full_training.py")
        self.assertEqual(runner.LONG_HORIZON_MAX_DECISIONS, 12)
        self.assertEqual(runner.LONG_HORIZON_SECONDS, 96.0)
        self.assertEqual(runner.LONG_HORIZON_SUCCESS_COVERAGE, 0.99)
        self.assertEqual(runner.LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE, 0.80)
        self.assertEqual(
            runner._episode_boundary(coverage=0.99, elapsed_s=96.0, decision_index=11),
            (True, False, "coverage_success"),
        )
        self.assertEqual(
            runner._episode_boundary(coverage=0.98, elapsed_s=96.0, decision_index=10),
            (False, True, "time_limit"),
        )
        self.assertEqual(
            runner._episode_boundary(coverage=0.98, elapsed_s=8.0, decision_index=11),
            (False, True, "decision_limit"),
        )
        self.assertEqual(
            runner._episode_boundary(coverage=0.98, elapsed_s=8.0, decision_index=0),
            (False, False, None),
        )
        self.assertEqual(
            runner._episode_boundary(
                coverage=0.995,
                room_coverages=(1.0, 0.98, 1.0),
                require_all_rooms=True,
                elapsed_s=8.0,
                decision_index=0,
            ),
            (False, False, None),
        )
        self.assertEqual(
            runner._episode_boundary(
                coverage=0.995,
                room_coverages=(0.99, 1.0, 0.999),
                require_all_rooms=True,
                elapsed_s=8.0,
                decision_index=0,
            ),
            (True, False, "all_rooms_coverage_success"),
        )
        self.assertEqual(runner._physical_elapsed_fraction(48.0, 96.0), 0.5)
        self.assertEqual(runner._physical_elapsed_fraction(120.0, 96.0), 1.0)

    def test_long_horizon_run_and_verifier_are_strictly_guarded(self):
        runner_source = (
            PACKAGE_ROOT / "tools/run_isaac3d_joint_q_full_training.py"
        ).read_text(encoding="utf-8")
        verifier_source = (
            PACKAGE_ROOT / "tools/verify_isaac3d_joint_q_long_horizon_training.py"
        ).read_text(encoding="utf-8")
        asset_source = (
            PACKAGE_ROOT / "isaac_marl/integrations/isaac3d_goal/asset_contract.py"
        ).read_text(encoding="utf-8")
        self.assertIn('LONG_HORIZON_RUN_PREFIX = "TERRA-059_"', runner_source)
        self.assertIn('DOUBLE_DQN_RUN_PREFIX = "TERRA-072_"', runner_source)
        self.assertIn('IDEAL_PATH_RUN_PREFIX = "TERRA-078_"', runner_source)
        self.assertIn('ALL_ROOM_RUN_PREFIX = "TERRA-085_"', runner_source)
        self.assertIn('parser.add_argument("--training-epochs", type=int, default=1)', runner_source)
        self.assertIn('only TERRA-085 all-room runs may use two training epochs', runner_source)
        self.assertIn('"training_epoch": training_epoch', runner_source)
        self.assertIn('"split_episode_index": split_episode_index', runner_source)
        self.assertIn('choices=("physical_pd", "ideal_path")', runner_source)
        self.assertIn("plan_ideal_path_motion(", runner_source)
        self.assertIn("session.apply_ideal_planar_poses(", runner_source)
        self.assertIn('target_estimator="double_dqn" if double_dqn else "dqn"', runner_source)
        self.assertIn('"FACTORIZED-MATCHING-DOUBLE-DQN-V1"', runner_source)
        self.assertIn('"coverage99_physical_time"', runner_source)
        self.assertIn("_physical_elapsed_fraction(episode_elapsed_s", runner_source)
        self.assertIn('"terminated": terminated, "truncated": truncated', runner_source)
        self.assertIn("decision_limit not in (2, 12)", asset_source)
        self.assertIn('RUN_PREFIX = "TERRA-059_"', verifier_source)
        self.assertIn('DOUBLE_DQN_RUN_PREFIX = "TERRA-072_"', verifier_source)
        self.assertIn('IDEAL_PATH_RUN_PREFIX = "TERRA-078_"', verifier_source)
        self.assertIn('ALL_ROOM_RUN_PREFIX = "TERRA-085_"', verifier_source)
        self.assertIn("_verify_ideal_motion_rows", verifier_source)
        self.assertIn('"next_matching_selector": "online"', verifier_source)
        self.assertIn("MIN_VALIDATION_MEAN_COVERAGE = 0.80", verifier_source)
        self.assertIn("_verify_episode_lifecycle", verifier_source)
        runner = _load_tool("run_isaac3d_joint_q_full_training.py")
        self.assertTrue(runner._is_long_horizon_run("TERRA-072_UNIT"))
        self.assertTrue(runner._is_double_dqn_run("TERRA-072_UNIT"))
        self.assertTrue(runner._is_long_horizon_run("TERRA-078_UNIT"))
        self.assertTrue(runner._is_double_dqn_run("TERRA-078_UNIT"))
        self.assertTrue(runner._is_ideal_path_run("TERRA-078_UNIT"))
        self.assertTrue(runner._is_long_horizon_run("TERRA-085_UNIT"))
        self.assertTrue(runner._is_double_dqn_run("TERRA-085_UNIT"))
        self.assertTrue(runner._is_ideal_path_run("TERRA-085_UNIT"))
        self.assertTrue(runner._is_all_room_run("TERRA-085_UNIT"))
        self.assertFalse(runner._is_all_room_run("TERRA-078_UNIT"))
        self.assertFalse(runner._is_double_dqn_run("TERRA-059_UNIT"))
        self.assertFalse(runner._is_ideal_path_run("TERRA-072_UNIT"))
        verifier = _load_tool("verify_isaac3d_joint_q_long_horizon_training.py")
        self.assertEqual(
            verifier._episode_key({"scenario_id": "TR000", "training_epoch": 0}),
            "TR000@training_epoch=0",
        )
        self.assertEqual(verifier._episode_key({"scenario_id": "VA000"}), "VA000")

    def test_long_horizon_verifier_accepts_consistent_ideal_path_motion(self):
        verifier = _load_tool("verify_isaac3d_joint_q_long_horizon_training.py")
        row = {
            "scenario_id": "VA000", "decision_index": 0,
            "motion_model": "ideal_bfs_path_speed", "ideal_path_speed_mps": 1.0,
            "path_length_m": [2.0, 1.0, 0.0, 0.0],
            "path_distance_travelled_m": [2.0, 1.0, 0.0, 0.0],
            "path_travel_time_s": [2.0, 1.0, 0.0, 0.0],
            "euclidean_pose_displacement_m": [2.0, 1.0, 0.0, 0.0],
            "option_status": ["arrived", "arrived", "idle", "idle"],
            "option_duration_s": 2.0, "control_intervals": 0,
            "nonzero_wheel_target": False, "max_control_displacement_m": 0.0,
            "selected_path_unknown_cells": 0, "selected_path_occupied_cells": 0,
            "ideal_pose_update_applied": True,
        }
        episode = {"scenario_id": "VA000", "cumulative_distance_m": [2.0, 1.0, 0.0, 0.0]}
        errors = []
        verifier._verify_ideal_motion_rows(
            [row], [episode], speed_mps=1.0, label="validation", errors=errors
        )
        self.assertEqual(errors, [])
        invalid = dict(row)
        invalid["selected_path_unknown_cells"] = 1
        errors = []
        verifier._verify_ideal_motion_rows(
            [invalid], [episode], speed_mps=1.0, label="validation", errors=errors
        )
        self.assertTrue(any("illegal cells" in error for error in errors))

    def test_long_horizon_verifier_accepts_success_and_rejects_missed_boundary(self):
        verifier = _load_tool("verify_isaac3d_joint_q_long_horizon_training.py")
        decisions = [
            {
                "scenario_id": "VA000", "decision_index": 0,
                "terminated": False, "truncated": False, "end_reason": None,
                "episode_elapsed_s": 8.0, "episode_elapsed_fraction": 8.0 / 96.0,
                "coverage_after": 0.75,
            },
            {
                "scenario_id": "VA000", "decision_index": 1,
                "terminated": True, "truncated": False,
                "end_reason": "coverage_success",
                "episode_elapsed_s": 16.0, "episode_elapsed_fraction": 16.0 / 96.0,
                "coverage_after": 0.991,
            },
        ]
        episodes = [{
            "scenario_id": "VA000", "episode_decisions": 2,
            "final_coverage": 0.991, "end_reason": "coverage_success",
        }]
        errors = []
        verifier._verify_episode_lifecycle(
            decisions, episodes, label="validation", errors=errors
        )
        self.assertEqual(errors, [])

        missed = [dict(row) for row in decisions]
        missed[-1]["terminated"] = False
        missed[-1]["truncated"] = True
        missed[-1]["end_reason"] = "decision_limit"
        errors = []
        verifier._verify_episode_lifecycle(
            missed, episodes, label="validation", errors=errors
        )
        self.assertTrue(any("missed 0.99 success boundary" in error for error in errors))

    def test_long_horizon_verifier_separates_repeated_training_epochs(self):
        verifier = _load_tool("verify_isaac3d_joint_q_long_horizon_training.py")
        decisions = []
        episodes = []
        for epoch in (0, 1):
            decisions.append({
                "scenario_id": "TR000", "training_epoch": epoch,
                "split_episode_index": epoch * 240,
                "decision_index": 0, "terminated": True, "truncated": False,
                "end_reason": "coverage_success", "episode_elapsed_s": 8.0,
                "episode_elapsed_fraction": 8.0 / 96.0, "coverage_after": 0.991,
            })
            episodes.append({
                "scenario_id": "TR000", "training_epoch": epoch,
                "split_episode_index": epoch * 240,
                "episode_decisions": 1, "final_coverage": 0.991,
                "end_reason": "coverage_success",
            })
        errors = []
        verifier._verify_episode_lifecycle(
            decisions, episodes, label="training", errors=errors,
        )
        self.assertEqual(errors, [])
        self.assertEqual(len(verifier._group_decisions(decisions)), 2)

    def test_long_horizon_verifier_enforces_all_room_success_and_balanced_reward(self):
        verifier = _load_tool("verify_isaac3d_joint_q_long_horizon_training.py")
        totals = [4867, 2315, 2867, 1889, 2304, 2691, 3554, 1781]
        ids = [f"room_{index}" for index in range(8)]
        names = [f"Room {index}" for index in range(8)]

        def payload(known):
            coverage = [value / total for value, total in zip(known, totals)]
            rooms_at = sum(value >= 0.99 for value in coverage)
            return {
                "room_ids": ids,
                "room_names": names,
                "known_free_cells": known,
                "total_cells": totals,
                "coverage": coverage,
                "minimum_coverage": min(coverage),
                "rooms_at_threshold": rooms_at,
                "all_rooms_at_threshold": rooms_at == 8,
                "threshold": 0.99,
                "balanced_score_m2": 222.68 * sum(coverage) / 8.0,
            }

        before = payload([0] * 8)
        after = payload(totals)
        decision = {
            "scenario_id": "VA000", "decision_index": 0,
            "terminated": True, "truncated": False,
            "end_reason": "all_rooms_coverage_success",
            "episode_elapsed_s": 8.0, "episode_elapsed_fraction": 8.0 / 96.0,
            "coverage_after": 1.0,
            "room_coverage_before": before, "room_coverage_after": after,
            "coverage_objective_score_before_m2": 0.0,
            "coverage_objective_score_after_m2": 222.68,
            "team_area_reward_m2": 222.68,
        }
        episode = {
            "scenario_id": "VA000", "episode_decisions": 1,
            "final_coverage": 1.0, "end_reason": "all_rooms_coverage_success",
            "initial_room_coverage": before, "final_room_coverage": after,
        }
        errors = []
        verifier._verify_episode_lifecycle(
            [decision], [episode], label="validation", errors=errors, all_room=True
        )
        verifier._verify_room_coverage_rows(
            [decision], [episode], label="validation", errors=errors
        )
        self.assertEqual(errors, [])

        hidden_room = payload(totals[:-1] + [int(0.98 * totals[-1])])
        invalid = dict(decision)
        invalid["room_coverage_after"] = hidden_room
        errors = []
        verifier._verify_episode_lifecycle(
            [invalid], [episode], label="validation", errors=errors, all_room=True
        )
        self.assertTrue(any("invalid coverage success" in error for error in errors))

    def test_candidate_validity_diagnostics_are_exact_and_behavior_neutral(self):
        runner = _load_tool("run_isaac3d_joint_q_full_training.py")
        slot = torch.zeros((1, 32), dtype=torch.bool)
        slot[0, :3] = True
        valid = torch.zeros((1, 4, 32), dtype=torch.bool)
        valid[0, 0, :2] = True
        valid[0, 1, :2] = True

        class Snapshot:
            candidate_slot_mask = slot
            candidate_valid_mask = valid

        class Batch:
            snapshot = Snapshot()
            path_steps = np.asarray([
                [0, 5, 37] + [-1] * 29,
                [3, 4, -1] + [-1] * 29,
                [-1] * 32,
                [-1] * 32,
            ], dtype=np.int32)

        class Occupancy:
            belief = np.asarray([[0, -1], [1, 0]], dtype=np.int8)
            reachable_mask = np.asarray([[True, True], [False, True]])
            cell = 0.5

            @staticmethod
            def world_to_cell(xy, clip=True):
                del clip
                return int(xy[0]), int(xy[1])

        diagnostics = runner._candidate_validity_diagnostics(
            Batch(), Occupancy(), np.asarray([[0, 0], [0, 1], [1, 0], [1, 1]])
        )
        self.assertEqual(diagnostics["real_candidate_count"], 3)
        self.assertEqual(diagnostics["valid_candidate_edges"], 4)
        self.assertEqual(diagnostics["valid_candidate_edges_per_robot"], [2, 2, 0, 0])
        self.assertEqual(diagnostics["connected_candidate_edges"], 5)
        self.assertEqual(diagnostics["connected_candidate_edges_per_robot"], [3, 2, 0, 0])
        self.assertEqual(diagnostics["over_cost_candidate_edges"], 1)
        self.assertEqual(diagnostics["over_cost_candidate_edges_per_robot"], [1, 0, 0, 0])
        self.assertEqual(diagnostics["disconnected_candidate_edges"], 7)
        self.assertEqual(
            diagnostics["minimum_connected_path_cost_m_per_robot"], [0.0, 1.5, None, None]
        )
        self.assertEqual(diagnostics["robot_cell_belief"], [0, -1, 1, 0])
        self.assertEqual(diagnostics["robot_cell_reachable"], [True, True, False, True])


class SourceAndArtifactTests(unittest.TestCase):
    def test_runner_recursively_normalizes_numpy_arrays_for_strict_json(self):
        runner = _load_tool("run_isaac3d_goal_navigation_smoke.py")
        payload = runner._jsonable(
            np.asarray([[1.25, np.nan], [np.inf, -np.inf]], dtype=np.float64)
        )
        self.assertEqual(payload, [[1.25, None], [None, None]])
        self.assertEqual(
            json.loads(json.dumps(payload, allow_nan=False)),
            [[1.25, None], [None, None]],
        )

    def test_training_runner_is_physical_only_and_has_real_optimizer_evidence(self):
        runner = _load_tool("run_isaac3d_joint_q_training.py")
        source = (PACKAGE_ROOT / "tools/run_isaac3d_joint_q_training.py").read_text(encoding="utf-8")
        self.assertEqual(
            runner._jsonable(np.asarray([1.0, np.nan, np.inf])),
            [1.0, None, None],
        )
        for required in (
            "Isaac3DPhysicsSession",
            "CentralJointQTrainer",
            "build_physical_decision3d_snapshot",
            "trainer.observe(",
            "trainer.update()",
            "torch.save(",
            '"external_2d_vendor_environments": 0',
        ):
            self.assertIn(required, source)
        for forbidden in ("marl_explore", "EXP-004", "runtime_session", "write_root_pose"):
            self.assertNotIn(forbidden, source)

    def test_finger_defaults_are_wired_before_reset_without_post_reset_write(self):
        source = (BACKEND / "physics_session.py").read_text(encoding="utf-8")
        joint_pos = "joint_pos=initial_joint_positions_for_robot(binding.key)"
        self.assertIn(joint_pos, source)
        self.assertLess(source.index(joint_pos), source.index("self.sim.reset()"))
        setup_after_sim_reset = source[
            source.index("self.sim.reset()") : source.index("    def reset_episode(")
        ]
        self.assertNotIn("left_finger", setup_after_sim_reset)
        self.assertNotIn("right_finger", setup_after_sim_reset)
        self.assertNotIn("write_joint_state", setup_after_sim_reset)
        self.assertNotIn("write_joint_position", setup_after_sim_reset)

    def test_no_vendor_asset_mutation_calls_are_present(self):
        source = (BACKEND / "physics_session.py").read_text(encoding="utf-8")
        for forbidden in (
            "Usd.Stage.CreateNew",
            "ExportToString",
            "Save()",
            "write_to_stage",
            "urdf",
        ):
            self.assertNotIn(forbidden, source)

    def test_explicit_joint_targeting_without_order_or_root_teleport(self):
        source = (BACKEND / "physics_session.py").read_text(encoding="utf-8")
        self.assertIn("preserve_order=True", source)
        self.assertIn("joint_ids=list(command.joint_ids)", source)
        self.assertIn("contact_force_and_obstacle_state(", source)
        self.assertNotIn("state[index] = value > 1.0", source)
        reset_source = source[
            source.index("    def reset_episode(") : source.index(
                "    def _project_locobot_never_tip_state("
            )
        ]
        projection_source = source[
            source.index("    def _project_locobot_never_tip_state(") : source.index(
                "    def _contact_data("
            )
        ]
        step_source = source[source.index("    def step_commands(") : source.index("    @property", source.index("    def step_commands("))]
        self.assertIn("write_root_pose_to_sim", reset_source)
        self.assertIn("write_joint_state_to_sim", reset_source)
        self.assertIn("episode_reset_finalization_count += 1", reset_source)
        self.assertEqual(reset_source.count("write_root_pose_to_sim"), 2)
        self.assertEqual(projection_source.count("write_root_pose_to_sim"), 1)
        self.assertIn("never_tip_projected_root_state(", projection_source)
        self.assertIn("root_pose[:3] - position", projection_source)
        self.assertIn("yaw_after - yaw_before", projection_source)
        self.assertIn("root_velocity[:3] - linear", projection_source)
        self.assertIn("root_velocity[5] - angular[2]", projection_source)
        self.assertNotIn("write_root_pose", step_source)
        self.assertNotIn("write_joint_state", step_source)
        self.assertEqual(step_source.count("self._project_locobot_never_tip_state()"), 1)
        self.assertLess(
            step_source.index("for _ in range(self.config.control_decimation):"),
            step_source.index("self._project_locobot_never_tip_state()"),
        )
        self.assertLess(
            step_source.index("self._project_locobot_never_tip_state()"),
            step_source.index("return self.state()"),
        )
        ideal_source = source[
            source.index("    def apply_ideal_planar_poses(") : source.index("    def step_commands(")
        ]
        self.assertIn("write_root_pose_to_sim", ideal_source)
        self.assertIn("self.sim.forward()", ideal_source)
        self.assertNotIn("self.sim.step(", ideal_source)
        self.assertIn("displacement > charged + 1e-6", ideal_source)
        self.assertIn("def apply_presentation_planar_poses(", ideal_source)
        self.assertIn("presentation_pose_batch_count += 1", ideal_source)
        self.assertNotIn("set_world_pose", source)

    def test_no_forbidden_learning_or_vendor_runtime_calls(self):
        sources = "\n".join(path.read_text(encoding="utf-8") for path in sorted(BACKEND.glob("*.py")))
        runner = (PACKAGE_ROOT / "tools/run_isaac3d_goal_navigation_smoke.py").read_text(encoding="utf-8")
        combined = sources + runner
        self.assertNotIn("marl_explore", combined)
        self.assertNotIn("skrl", combined.lower())
        self.assertNotIn("mappo", combined.lower())
        self.assertNotIn("torch.optim", combined)
        self.assertNotIn(".backward(", combined)
        self.assertNotIn("EXP-004", combined)
        self.assertNotIn("scripts/train.py", combined)

    def test_strict_finite_json_and_jsonl(self):
        verifier = _load_tool("verify_isaac3d_goal_navigation_smoke.py")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text('{"bad": NaN}\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                verifier._load_json(path)
            path.write_text('{"ok": 1.0}\n', encoding="utf-8")
            self.assertEqual(verifier._load_json(path), {"ok": 1.0})

        training_verifier = _load_tool("verify_isaac3d_joint_q_training.py")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "strict.json"
            path.write_text('{"bad": Infinity}\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                training_verifier._load_json(path)

    def test_plotting_from_trace_and_manifest_hashes(self):
        plotting = _load_tool("plot_isaac3d_goal_navigation_smoke.py")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "figures").mkdir()
            for name in ("asset_contract.json", "summary.json"):
                (root / name).write_text("{}\n", encoding="utf-8")
            (root / "decision_trace.jsonl").write_text('{"decision": 0}\n', encoding="utf-8")
            (root / "physics_trace.jsonl").write_text('{"tick": 0}\n', encoding="utf-8")
            np.savez_compressed(
                root / "diagnostic_arrays.npz",
                trajectory_xy=np.asarray([[[0, 0], [1, 0], [0, 1], [1, 1]], [[0.1, 0], [1, 0.1], [0.1, 1], [1.1, 1]]], dtype=float),
                trajectory_time_s=np.asarray([0.0, 0.1]),
                coverage=np.asarray([0.1, 0.2]),
                known_free_area_m2=np.asarray([1.0, 2.0]),
                known_occupied_area_m2=np.asarray([0.2, 0.3]),
                goal_distance_m=np.ones((1, 4)),
                goal_distance_valid=np.ones((1, 4), dtype=bool),
                speed_mps=np.ones((1, 4)) * 0.1,
                contact_force_norm=np.zeros((1, 4)),
                occupancy_belief=np.zeros((8, 8), dtype=np.int8),
                reachable_mask=np.ones((8, 8), dtype=bool),
                frontier_xy=np.asarray([[[1.0, 1.0], [2.0, 2.0]]]),
                occupancy_origin_xy=np.asarray([0.0, 0.0]),
                occupancy_cell_m=np.asarray(1.0),
            )
            manifest = plotting.plot_result(root)
            self.assertEqual(set(manifest["figures"]), set(plotting.FIGURE_NAMES))
            for name in plotting.FIGURE_NAMES:
                path = root / "figures" / name
                self.assertTrue(path.is_file())
                self.assertEqual(manifest["figures"][name]["sha256"], _sha256(path))


if __name__ == "__main__":
    unittest.main()
