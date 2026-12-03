"""Pure/static tests for the TERRA-019A2C flat-ground support-contact probe."""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "isaac_marl" / "tools" / "probe_isaac3d_support_contacts.py"
SPEC = importlib.util.spec_from_file_location("terra019a2c_probe", TOOL)
assert SPEC is not None and SPEC.loader is not None
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def _metadata() -> dict:
    robots = []
    for index, robot_type in enumerate(M.ROBOT_TYPES):
        robots.append(
            {
                "robot_index": index,
                "robot_type": robot_type,
                "spawn_xy": list(M.SPAWNS_XY[index]),
                "body_names": ["base", "left_wheel", "right_wheel", "caster"],
            }
        )
    return {
        "schema_version": M.METADATA_SCHEMA,
        "control_dt_s": M.PHYSICS_DT * M.CONTROL_DECIMATION,
        "robots": robots,
        "contact_views": {"all_bodies_valid": True, "wheels_valid": True},
        "ground": {"path": M.GROUND_PATH},
        "runtime_counts": {
            "fresh_isaac_processes": 1,
            "vendor_worlds_loaded": 0,
            "production_drive_changes": 0,
            "root_pose_writes_after_reset": 0,
            "external_2d_vendor_environments": 0,
            "optimizer_steps": 0,
        },
        "vendor_pre": {"exact": True},
    }


def _rows(
    *, wheel_force: float, caster_force: float, displacement_per_tick: float
) -> list[dict]:
    rows = []
    global_tick = 0
    for phase, command_v, ticks in M.PHASES:
        for phase_tick in range(ticks):
            global_tick += 1
            robots = []
            drive_tick = max(0, global_tick - M.PHASES[0][2])
            for index, robot_type in enumerate(M.ROBOT_TYPES):
                target = command_v / M.WHEEL_RADII_M[index]
                bodies = []
                for name in ("base", "left_wheel", "right_wheel", "caster"):
                    ground = wheel_force if "wheel" in name else caster_force if name == "caster" else 0.0
                    bodies.append(
                        {
                            "body_id": len(bodies),
                            "body_name": name,
                            "body_path": f"/robot_{index}/{name}",
                            "position_w": [0.0, 0.0, 0.0],
                            "net_force_w": [0.0, 0.0, ground],
                            "net_force_norm_n": ground,
                            "ground_force_w": [0.0, 0.0, ground],
                            "ground_force_norm_n": ground,
                        }
                    )
                robots.append(
                    {
                        "robot_index": index,
                        "robot_type": robot_type,
                        "command_body_v_mps": command_v,
                        "wheel_command_radps": [target, target],
                        "wheel_measured_radps": [target, target],
                        "wheel_body_names": ["left_wheel", "right_wheel"],
                        "root": {
                            "position_xyz": [drive_tick * displacement_per_tick, float(index), 0.0],
                            "quaternion_wxyz": [1.0, 0.0, 0.0, 0.0],
                            "rpy_rad": [0.0, 0.0, 0.0],
                            "linear_velocity_xyz": [0.0, 0.0, 0.0],
                            "angular_velocity_xyz": [0.0, 0.0, 0.0],
                        },
                        "bodies": bodies,
                    }
                )
            rows.append(
                {
                    "schema_version": M.TRACE_SCHEMA,
                    "global_tick": global_tick,
                    "phase": phase,
                    "phase_tick": phase_tick,
                    "elapsed_s": global_tick * M.PHYSICS_DT * M.CONTROL_DECIMATION,
                    "robots": robots,
                }
            )
    return rows


def _zero_filtered_ground(rows: list[dict]) -> None:
    for row in rows:
        for robot in row["robots"]:
            for body in robot["bodies"]:
                body["ground_force_w"] = [0.0, 0.0, 0.0]
                body["ground_force_norm_n"] = 0.0


class PureClassifierTests(unittest.TestCase):
    def test_quaternion_identity_to_zero_rpy(self):
        self.assertEqual(M.quaternion_to_rpy_wxyz((1.0, 0.0, 0.0, 0.0)), (0.0, 0.0, 0.0))

    def test_wheel_targets(self):
        left, right = M.wheel_targets(0.05, 0.05)
        self.assertAlmostEqual(left, 1.0)
        self.assertAlmostEqual(right, 1.0)

    def test_non_drive_support_geometry_diagnosis(self):
        diagnosis, metrics = M.classify_support_contact(
            _metadata(), _rows(wheel_force=0.0, caster_force=30.0, displacement_per_tick=0.0)
        )
        self.assertEqual(diagnosis, "LOCOBOT_NONDRIVE_SUPPORT_GEOMETRY")
        self.assertEqual(
            metrics["per_type"]["locobot"]["ranked_support_bodies"][0]["body_name"],
            "caster",
        )

    def test_flat_ground_motion_is_world_context_diagnosis(self):
        displacement = 0.05 * M.PHYSICS_DT * M.CONTROL_DECIMATION
        diagnosis, _ = M.classify_support_contact(
            _metadata(),
            _rows(wheel_force=30.0, caster_force=0.0, displacement_per_tick=displacement),
        )
        self.assertEqual(diagnosis, "VENDOR_WORLD_CONTACT_CONTEXT_FAILURE")

    def test_wheel_contact_without_motion_is_drive_coupling(self):
        diagnosis, _ = M.classify_support_contact(
            _metadata(), _rows(wheel_force=30.0, caster_force=0.0, displacement_per_tick=0.0)
        )
        self.assertEqual(diagnosis, "LOCOBOT_DRIVE_COUPLING_FAILURE")

    def test_net_force_recovers_filter_gap_and_wheel_side_asymmetry(self):
        rows = _rows(wheel_force=0.0, caster_force=30.0, displacement_per_tick=0.0)
        _zero_filtered_ground(rows)
        diagnosis, metrics = M.classify_support_contact(
            _metadata(), rows, support_force_field="net_force_norm_n"
        )
        self.assertEqual(diagnosis, "LOCOBOT_NONDRIVE_SUPPORT_GEOMETRY")
        self.assertEqual(metrics["support_force_field"], "net_force_norm_n")
        self.assertEqual(
            metrics["per_type"]["locobot"]["minimum_wheel_side_contact_rate_over_1n"],
            0.0,
        )


class StaticSafetyTests(unittest.TestCase):
    def test_import_prefix_has_no_isaac_or_torch(self):
        source = TOOL.read_text(encoding="utf-8")
        prefix = source.split("def _run", 1)[0]
        self.assertNotIn("from isaaclab", prefix)
        self.assertNotIn("import isaaclab", prefix)
        self.assertNotIn("import torch", prefix)

    def test_no_root_pose_write_or_vendor_2d_runtime(self):
        source = TOOL.read_text(encoding="utf-8")
        self.assertNotIn("write_root_pose", source)
        self.assertNotIn("ExploreMARLEnv", source)
        self.assertNotIn("marl_explore", source)

    def test_result_root_under_vendor_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            environment = root / "environment"
            environment.mkdir()
            with self.assertRaises(M.SupportDiagnosticError):
                M._validate_result_root(environment / "bad", environment)

    def test_phase_and_shape_contract(self):
        self.assertEqual(M.PHASES, (("settle", 0.0, 30), ("low_speed_straight", 0.05, 45)))
        self.assertEqual(M.ROBOT_TYPES, ("locobot", "locobot", "locobot", "stretch"))
        self.assertEqual(sum(ticks for _, _, ticks in M.PHASES), 75)

    def test_persisted_result_verifies_and_plots_two_figures(self):
        metadata = _metadata()
        rows = _rows(wheel_force=0.0, caster_force=30.0, displacement_per_tick=0.0)
        diagnosis, metrics = M.classify_support_contact(metadata, rows)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            M._write_json_exclusive(root / "metadata.json", metadata)
            trace = root / "support_contact_trace.jsonl"
            with trace.open("x", encoding="utf-8", newline="\n") as handle:
                for row in rows:
                    handle.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
            summary = {
                "schema_version": M.SUMMARY_SCHEMA,
                "status": "PASS",
                "diagnosis": diagnosis,
                "diagnosis_count": 1,
                "metrics": metrics,
                "trace_rows": 75,
                "phase_counts": {"settle": 30, "low_speed_straight": 45},
                "articulation_count": 4,
                "wheel_sensor_count": 8,
                "all_body_sensor_count": 16,
                "vendor_pre": {"exact": True},
                "vendor_post": {"exact": True},
                "metadata_sha256": M._hash_file(root / "metadata.json"),
                "trace_sha256": M._hash_file(trace),
            }
            M._write_json_exclusive(root / "summary.json", summary)
            verified = M.verify_result(root)
            self.assertTrue(verified["verified"])
            self.assertEqual(M._plot(root), 0)
            expected = {
                "per_body_support_contact.png",
                "wheel_traction_vs_root_motion.png",
                "figure_manifest.json",
            }
            self.assertEqual({path.name for path in (root / "figures").iterdir()}, expected)

    def test_authoritative_audit_is_append_only_and_uses_net_force(self):
        metadata = _metadata()
        rows = _rows(wheel_force=0.0, caster_force=30.0, displacement_per_tick=0.0)
        caster_names = (
            "locobot_front_caster_link",
            "locobot_bump_caster_link",
            "locobot_front_caster_link",
        )
        for robot_index, caster_name in enumerate(caster_names):
            metadata["robots"][robot_index]["body_names"][-1] = caster_name
            for row in rows:
                row["robots"][robot_index]["bodies"][-1]["body_name"] = caster_name
        _zero_filtered_ground(rows)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            M._write_json_exclusive(root / "metadata.json", metadata)
            trace = root / "support_contact_trace.jsonl"
            with trace.open("x", encoding="utf-8", newline="\n") as handle:
                for row in rows:
                    handle.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
            summary = {
                "schema_version": M.SUMMARY_SCHEMA,
                "status": "PARTIAL",
                "diagnosis": "UNRESOLVED",
                "diagnosis_count": 1,
                "trace_rows": 75,
                "phase_counts": {"settle": 30, "low_speed_straight": 45},
                "articulation_count": 4,
                "wheel_sensor_count": 8,
                "all_body_sensor_count": 16,
                "vendor_pre": {"exact": True},
                "vendor_post": {"exact": True},
                "metadata_sha256": M._hash_file(root / "metadata.json"),
                "trace_sha256": M._hash_file(trace),
            }
            M._write_json_exclusive(root / "summary.json", summary)
            audit = M.audit_result(root)
            self.assertEqual(audit["authoritative_diagnosis"], "LOCOBOT_NONDRIVE_SUPPORT_GEOMETRY")
            self.assertEqual(audit["support_force_field"], "net_force_norm_n")
            with self.assertRaises(FileExistsError):
                M.audit_result(root)


if __name__ == "__main__":
    unittest.main(verbosity=2)
