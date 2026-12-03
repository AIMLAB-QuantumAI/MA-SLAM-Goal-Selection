from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from isaac_marl.active3d.recording.checkpoint_video import (
    CheckpointVideoError,
    DeterministicVideoWriter,
    VideoSpec,
    jsonable,
    selection_is_valid,
    sha256_file,
)
from isaac_marl.active3d.recording.inference_map import (
    InferenceMapVisualizationError,
    render_inference_map,
)


ROOT = Path(__file__).resolve().parents[3]


def _load_recording_tool():
    path = ROOT / "isaac_marl" / "tools" / "record_isaac3d_joint_q_checkpoint.py"
    spec = importlib.util.spec_from_file_location("checkpoint_recording_runner", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class VideoSpecTests(unittest.TestCase):
    def test_contract_and_duplicate_factor(self):
        spec = VideoSpec()
        spec.validate()
        self.assertEqual(spec.duplicate_factor, 2)

        ideal_endpoint_spec = VideoSpec(sample_fps=1)
        ideal_endpoint_spec.validate()
        self.assertEqual(ideal_endpoint_spec.duplicate_factor, 30)

    def test_rejects_subminimum_resolution_and_fractional_duplication(self):
        with self.assertRaisesRegex(CheckpointVideoError, "1280x720"):
            VideoSpec(width=640, height=480).validate()
        with self.assertRaisesRegex(CheckpointVideoError, "integer multiple"):
            VideoSpec(sample_fps=12, encoding_fps=30).validate()


class PureRecordingTests(unittest.TestCase):
    def test_inference_map_renders_shared_belief_crops_and_free_paths(self):
        belief = np.full((40, 60), -1, dtype=np.int8)
        belief[10:31, 8:53] = 0
        belief[20, 30] = 1
        robots = np.asarray([[1.0, 1.0], [2.0, 1.0], [1.0, 2.0], [2.0, 2.0]])
        candidates = np.zeros((32, 2), dtype=np.float64)
        candidates[:4] = np.asarray([[2.5, 1.0], [3.0, 1.5], [1.5, 3.0], [3.0, 3.0]])
        slots = np.zeros(32, dtype=np.bool_)
        slots[:4] = True
        paths = [
            ((10, 10), (10, 11), (10, 12)),
            ((12, 12), (12, 13)),
            None,
            ((15, 15), (15, 16), (15, 17)),
        ]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "decision_000.png"
            row = render_inference_map(
                output,
                belief=belief,
                origin_xy=(0.0, 0.0),
                cell_m=0.1,
                robot_xy=robots,
                robot_yaw_rad=np.zeros(4),
                candidate_world_xy=candidates,
                candidate_slot_mask=slots,
                selected_paths=paths,
                selected_goals_xy=[(1.25, 1.05), (1.35, 1.25), None, (1.75, 1.55)],
                selected_actions=[0, 1, 32, 3],
                decision_index=0,
                coverage=0.25,
            )
            self.assertTrue(output.is_file())
            self.assertGreater(row["bytes"], 10_000)
            self.assertEqual(row["semantic_contract"], "robot_centric_crops_of_shared_merged_belief")
            self.assertEqual(row["selected_path_unknown_cells"], 0)
            self.assertEqual(row["selected_path_occupied_cells"], 0)

    def test_inference_map_rejects_unknown_selected_path(self):
        belief = np.full((8, 8), -1, dtype=np.int8)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(InferenceMapVisualizationError, "not entirely current FREE"):
                render_inference_map(
                    Path(directory) / "bad.png",
                    belief=belief,
                    origin_xy=(0.0, 0.0),
                    cell_m=0.1,
                    robot_xy=np.zeros((4, 2)),
                    robot_yaw_rad=np.zeros(4),
                    candidate_world_xy=np.zeros((32, 2)),
                    candidate_slot_mask=np.zeros(32, dtype=np.bool_),
                    selected_paths=[((0, 0),), None, None, None],
                    selected_goals_xy=[(0.05, 0.05), None, None, None],
                    selected_actions=[0, 32, 32, 32],
                    decision_index=0,
                    coverage=0.0,
                )

    def test_long_horizon_lifecycle_and_source_trace_are_supported(self):
        module = _load_recording_tool()
        lifecycle = module._recording_lifecycle(
            {
                "protocol": {"decisions_per_scenario": 12},
                "episode_lifecycle": {
                    "mode": "coverage99_physical_time",
                    "max_decisions": 12,
                    "option_timeout_s": 8.0,
                    "episode_horizon_s": 96.0,
                    "success_coverage": 0.99,
                },
            }
        )
        self.assertEqual(lifecycle["decision_limit"], 12)
        self.assertEqual(lifecycle["episode_horizon_s"], 96.0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "validation.jsonl"
            rows = [
                {
                    "scenario_id": "VA000",
                    "decision_index": index,
                    "terminated": False,
                    "truncated": index == 11,
                }
                for index in range(12)
            ]
            path.write_text(
                "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
            )
            loaded = module._load_source_decisions(
                path, "VA000", maximum_decisions=lifecycle["decision_limit"]
            )
        self.assertEqual(len(loaded), 12)
        self.assertEqual([row["decision_index"] for row in loaded], list(range(12)))

    def test_legacy_lifecycle_stays_two_decisions(self):
        module = _load_recording_tool()
        lifecycle = module._recording_lifecycle(
            {"protocol": {"decisions_per_scenario": 2}}
        )
        self.assertEqual(lifecycle["mode"], "legacy_two_decision")
        self.assertEqual(lifecycle["decision_limit"], 2)
        self.assertIsNone(lifecycle["episode_horizon_s"])

    def test_ideal_path_lifecycle_uses_source_motion_speed_without_physical_timeout(self):
        module = _load_recording_tool()
        lifecycle = module._recording_lifecycle(
            {
                "protocol": {"decisions_per_scenario": 12},
                "episode_lifecycle": {
                    "mode": "coverage99_ideal_path_time",
                    "max_decisions": 12,
                    "option_timeout_s": None,
                    "episode_horizon_s": 96.0,
                    "success_coverage": 0.99,
                },
                "motion_model": {
                    "name": "ideal_bfs_path_speed",
                    "speed_mps": 1.0,
                },
            }
        )
        self.assertEqual(lifecycle["motion_model"], "ideal_bfs_path_speed")
        self.assertEqual(lifecycle["ideal_path_speed_mps"], 1.0)
        self.assertEqual(lifecycle["episode_horizon_s"], 96.0)
        self.assertEqual(lifecycle["option_timeout_s"], 8.0)
        with self.assertRaisesRegex(RuntimeError, "requires ideal_bfs_path_speed"):
            module._recording_lifecycle(
                {
                    "protocol": {"decisions_per_scenario": 12},
                    "episode_lifecycle": {
                        "mode": "coverage99_ideal_path_time",
                        "max_decisions": 12,
                        "episode_horizon_s": 96.0,
                        "success_coverage": 0.99,
                    },
                    "motion_model": {"name": "physical_bfs_lookahead_pd"},
                }
            )

    def test_exact_matching_private_idle_contract(self):
        valid = np.zeros((4, 32), dtype=np.bool_)
        valid[:, 0] = True
        self.assertTrue(selection_is_valid([0, 33, 34, 35], valid, 32))
        self.assertFalse(selection_is_valid([0, 32, 34, 35], valid, 32))
        self.assertFalse(selection_is_valid([0, 0, 34, 35], valid, 32))

    def test_strict_json_rejects_nonfinite(self):
        with self.assertRaisesRegex(CheckpointVideoError, "NaN/Inf"):
            jsonable({"bad": np.float64(np.inf)})

    def test_writer_persists_h264_and_deterministic_raw_archive(self):
        spec = VideoSpec()
        frame_a = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame_a[..., 1] = 80
        frame_b = frame_a.copy()
        frame_b[300:420, 560:720] = (220, 30, 30)
        archive_hashes = []
        for attempt in range(2):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve(strict=True)
                writer = DeterministicVideoWriter(root, spec)
                hashes = [
                    writer.append(frame_a, hud_lines=["frame 0", "physical"]),
                    writer.append(frame_b, hud_lines=["frame 1", "physical"]),
                ]
                stats = writer.close()
                self.assertEqual(stats["unique_frame_count"], 2)
                self.assertEqual(stats["encoded_frame_count"], 4)
                self.assertNotEqual(hashes[0], hashes[1])
                self.assertGreater(stats["video_bytes"], 0)
                archive_hashes.append(sha256_file(root / "camera_frames.zip"))
        self.assertEqual(archive_hashes[0], archive_hashes[1])


class ToolBoundaryTests(unittest.TestCase):
    def test_runner_keeps_physical_and_zero_epsilon_boundaries(self):
        source = (ROOT / "isaac_marl" / "tools" / "record_isaac3d_joint_q_checkpoint.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("enable_cameras=True", source)
        self.assertIn("headless=False", source)
        self.assertIn("session.step_commands(commands)", source)
        self.assertIn("plan_ideal_path_motion(", source)
        self.assertIn("session.apply_ideal_planar_poses(", source)
        self.assertIn("sample_fps=30 if ideal_path else 15", source)
        self.assertIn("session.apply_presentation_planar_poses(", source)
        self.assertIn("sample_ideal_path_pose(", source)
        self.assertIn("epsilon=0.0", source)
        self.assertNotIn("marl_explore", source)
        self.assertNotIn("write_root_pose_to_sim", source)
        control_loop = source[
            source.index("for _ in range(max_ticks + 1):") :
            source.index("next_physical = session.state()")
        ]
        self.assertEqual(control_loop.count("capture_frame("), 1)
        self.assertLess(
            control_loop.index("capture_frame("),
            control_loop.index("session.step_commands(commands)"),
        )
        motion_match_start = source.index("\n                motion_match = True")
        ideal_replay = source[
            source.index("if ideal_path:", motion_match_start) :
            source.index("row = {", motion_match_start)
        ]
        self.assertEqual(ideal_replay.count("capture_frame("), 0)
        self.assertIn("presentation_records.append(", ideal_replay)
        self.assertIn(
            "until every source\n            # RayCaster observation",
            source,
        )
        camera_source = (
            ROOT
            / "isaac_marl"
            / "isaac_marl"
            / "active3d"
            / "recording"
            / "checkpoint_video.py"
        ).read_text(encoding="utf-8")
        self.assertIn("capture_viewport_to_file", camera_source)
        self.assertIn("self.sim.render()", camera_source)
        self.assertNotIn("timeline.pause()", camera_source)
        self.assertNotIn("timeline.play()", camera_source)

    def test_verifier_is_importable_without_isaac(self):
        path = ROOT / "isaac_marl" / "tools" / "verify_isaac3d_checkpoint_recording.py"
        spec = importlib.util.spec_from_file_location("recording_verifier", path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        source = path.read_text(encoding="utf-8")
        self.assertIn('summary.get("source_decision_count", 2)', source)
        self.assertNotIn("len(decisions) == 2", source)
        self.assertNotIn("scenario_held_out_va000", source)
        self.assertIn("held_out_checkpoint_ideal_path_replay", source)


if __name__ == "__main__":
    unittest.main()
