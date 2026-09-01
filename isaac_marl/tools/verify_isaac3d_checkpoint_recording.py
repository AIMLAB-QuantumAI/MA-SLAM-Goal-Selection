"""Independently verify a persisted physical or TERRA-078 ideal-path checkpoint recording."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import sys
from typing import Any
import zipfile


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True)
    parser.add_argument("--result-root", required=True)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--source-training-summary", required=True)
    parser.add_argument("--source-training-manifest", required=True)
    return parser


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repo / "isaac_marl").resolve(strict=True)))
    from isaac_marl.active3d.recording import sha256_file

    result_root = Path(args.result_root).resolve(strict=True)
    checkpoint = Path(args.checkpoint).resolve(strict=True)
    source_summary_path = Path(args.source_training_summary).resolve(strict=True)
    source_manifest_path = Path(args.source_training_manifest).resolve(strict=True)
    environment_root = (repo / "environment").resolve(strict=True)
    try:
        if os.path.commonpath((os.path.normcase(str(result_root)), os.path.normcase(str(environment_root)))) == os.path.normcase(str(environment_root)):
            raise RuntimeError("recording output resolves under immutable environment/**")
    except ValueError:
        pass

    expected_names = {
        "camera_frames.zip",
        "checkpoint_episode.mp4",
        "decisions.jsonl",
        "frame_trace.jsonl",
        "summary.json",
        "video_manifest.json",
    }
    actual_names = {path.name for path in result_root.iterdir() if path.is_file()}
    summary = _json(result_root / "summary.json")
    manifest = _json(result_root / "video_manifest.json")
    source_summary = _json(source_summary_path)
    source_manifest = _json(source_manifest_path)
    decisions = _jsonl(result_root / "decisions.jsonl")
    frames = _jsonl(result_root / "frame_trace.jsonl")
    artifacts = manifest.get("artifacts", {})
    expected_decisions = summary.get("source_decision_count", 2)
    decision_indices = [row.get("decision_index") for row in decisions]
    decision_count_valid = (
        isinstance(expected_decisions, int)
        and not isinstance(expected_decisions, bool)
        and expected_decisions > 0
        and len(decisions) == expected_decisions
        and decision_indices == list(range(expected_decisions))
    )

    artifact_hashes_match = all(
        name in artifacts
        and artifacts[name]["sha256"] == sha256_file(result_root / name)
        and artifacts[name]["bytes"] == (result_root / name).stat().st_size
        for name in ("checkpoint_episode.mp4", "camera_frames.zip", "frame_trace.jsonl", "decisions.jsonl", "summary.json")
    )
    frame_archive_valid = True
    archived_hashes: list[str] = []
    from io import BytesIO
    import hashlib
    from PIL import Image

    with zipfile.ZipFile(result_root / "camera_frames.zip", "r") as archive:
        entries = archive.infolist()
        expected_entries = [f"frames/{index:06d}.png" for index in range(len(frames))]
        if [entry.filename for entry in entries] != expected_entries:
            frame_archive_valid = False
        for entry in entries:
            payload = archive.read(entry)
            archived_hashes.append(hashlib.sha256(payload).hexdigest())
            with Image.open(BytesIO(payload)) as image:
                if image.size != (1280, 720) or image.mode != "RGB":
                    frame_archive_valid = False

    frame_trace_hashes_match = archived_hashes == [row.get("raw_png_sha256") for row in frames]
    import imageio_ffmpeg

    reader = imageio_ffmpeg.read_frames(str(result_root / "checkpoint_episode.mp4"), pix_fmt="rgb24")
    video_meta = next(reader)
    reader.close()
    codec = str(video_meta.get("codec", "")).lower()
    video_size = tuple(video_meta.get("size", ()))
    video_fps = float(video_meta.get("fps", 0.0))
    video_duration = float(video_meta.get("duration", 0.0))
    encoding = manifest.get("encoding", {})
    classification = manifest.get("classification")
    smooth_ideal_path = classification == "held_out_checkpoint_ideal_path_smooth_replay"
    ideal_path = classification in {
        "held_out_checkpoint_ideal_path_replay",
        "held_out_checkpoint_ideal_path_smooth_replay",
    }
    expected_sample_fps = 30 if smooth_ideal_path else (1 if ideal_path else 15)
    expected_duplicate_factor = 1 if smooth_ideal_path else (30 if ideal_path else 2)
    expected_duration = float(encoding.get("duration_s", -1.0))
    video_contract = (
        codec in {"h264", "avc1"}
        and video_size == (1280, 720)
        and math.isclose(video_fps, 30.0, rel_tol=0.0, abs_tol=0.01)
        and math.isclose(video_duration, expected_duration, rel_tol=0.0, abs_tol=0.1)
        and encoding.get("codec") == "libx264"
        and encoding.get("pixel_format") == "yuv420p"
        and encoding.get("sample_fps") == expected_sample_fps
        and encoding.get("encoding_fps") == 30
        and encoding.get("duplicate_factor") == expected_duplicate_factor
        and encoding.get("unique_frame_count") == len(frames)
        and encoding.get("encoded_frame_count") == len(frames) * expected_duplicate_factor
    )
    inference_map_info = manifest.get("inference_map_visualization")
    inference_map_valid = inference_map_info is None
    if inference_map_info is not None:
        map_root = result_root / str(inference_map_info.get("directory", ""))
        map_manifest_path = result_root / str(inference_map_info.get("manifest", ""))
        if map_root.is_dir() and map_manifest_path.is_file():
            map_manifest = _json(map_manifest_path)
            map_frames = map_manifest.get("frames", [])
            expected_map_names = {f"decision_{index:03d}.png" for index in range(expected_decisions)} | {"manifest.json"}
            actual_map_names = {path.name for path in map_root.iterdir() if path.is_file()}
            inference_map_valid = (
                map_manifest.get("schema_version") == "inference-map-visualization-v1"
                and map_manifest.get("semantic_contract") == "robot_centric_crops_of_shared_merged_belief"
                and inference_map_info.get("manifest_sha256") == sha256_file(map_manifest_path)
                and inference_map_info.get("frames") == expected_decisions == len(map_frames)
                and actual_map_names == expected_map_names
                and all(
                    row.get("decision_index") == index
                    and row.get("file") == f"decision_{index:03d}.png"
                    and row.get("selected_path_unknown_cells") == 0
                    and row.get("selected_path_occupied_cells") == 0
                    and row.get("bytes") == (map_root / row["file"]).stat().st_size
                    and row.get("sha256") == sha256_file(map_root / row["file"])
                    for index, row in enumerate(map_frames)
                )
            )
    source_checkpoint_hash = source_manifest["artifacts"]["checkpoint.pt"]["sha256"]
    classification_valid = classification in {
        "held_out_checkpoint_physical_replay",
        "held_out_checkpoint_ideal_path_replay",
        "held_out_checkpoint_ideal_path_smooth_replay",
    }
    expected_summary_schema = (
        "terra084-checkpoint-smooth-ideal-path-recording-v1"
        if smooth_ideal_path
        else (
            "terra083-checkpoint-ideal-path-recording-v1"
            if ideal_path
            else "terra032-checkpoint-physical-recording-v1"
        )
    )
    scenario_id = summary.get("scenario_id")
    checks = {
        "exact_artifact_set": actual_names == expected_names,
        "summary_schema": summary.get("schema_version") == expected_summary_schema,
        "summary_pass": summary.get("status") == "PASS" and all(summary.get("checks", {}).values()),
        "manifest_schema": manifest.get("schema_version") == "active-exploration-video-manifest-v1",
        "classification": classification_valid,
        "scenario_held_out": (
            isinstance(scenario_id, str)
            and scenario_id.startswith("VA")
            and manifest.get("scenario", {}).get("id") == scenario_id
            and manifest.get("scenario", {}).get("split") == "model_selection_validation"
        ),
        "checkpoint_hash_exact": sha256_file(checkpoint) == source_checkpoint_hash == summary.get("checkpoint_sha256"),
        "model_hash_exact": summary.get("checkpoint_model_sha256") == source_summary.get("checkpoint_model_sha256"),
        "artifact_hashes_match": artifact_hashes_match,
        "frame_archive_valid": frame_archive_valid,
        "frame_trace_hashes_match": frame_trace_hashes_match,
        "frame_rows_complete": len(frames) > 2 and all(int(row["frame_index"]) == index for index, row in enumerate(frames)),
        "decision_rows_complete": decision_count_valid,
        "exact_matching": all(row.get("matching_valid") is True for row in decisions),
        "source_actions_reproduced": all(row.get("source_action_match") is True for row in decisions),
        "finite_trace": all(
            math.isfinite(float(row[key]))
            for row in frames
            for key in ("physical_time_s", "luminance_std")
        ),
        "video_contract": video_contract,
        "inference_map_visualizations": inference_map_valid,
        "limitations_disclosed": len(manifest.get("limitations", [])) >= 4,
    }
    if ideal_path:
        checks.update(
            {
                "ideal_motion_model": summary.get("motion_model", {}).get("name")
                == "ideal_bfs_path_speed",
                "source_motion_reproduced": all(
                    row.get("source_motion_match") is True for row in decisions
                ),
                "ideal_path_rows": all(
                    row.get("motion_model") == "ideal_bfs_path_speed"
                    and row.get("control_intervals") == 0
                    and row.get("nonzero_wheel_target") is False
                    and row.get("selected_path_unknown_cells") == 0
                    and row.get("selected_path_occupied_cells") == 0
                    and isinstance(row.get("path_length_m"), list)
                    and isinstance(row.get("path_distance_travelled_m"), list)
                    and isinstance(row.get("path_travel_time_s"), list)
                    for row in decisions
                ),
                "declared_pose_write_counts": (
                    summary.get("counts", {}).get("ideal_navigation_batches", 0) > 0
                    and summary.get("counts", {}).get("ideal_navigation_pose_writes")
                    == 4 * summary.get("counts", {}).get("ideal_navigation_batches", 0)
                    and summary.get("runtime_counts", {}).get(
                        "root_pose_teleports_during_navigation"
                    )
                    == summary.get("counts", {}).get("ideal_navigation_pose_writes")
                ),
                "kinematic_not_physical": (
                    summary.get("runtime_counts", {}).get("isaac3d_ideal_path_sessions") == 1
                    and summary.get("runtime_counts", {}).get("isaac3d_physical_sessions") == 0
                    and summary.get("metrics", {}).get("physical_duration_s") is None
                    and float(summary.get("metrics", {}).get("simulated_duration_s", 0.0)) > 0.0
                ),
            }
        )
    if smooth_ideal_path:
        maximum_frame_step_m = max(
            (
                math.hypot(
                    float(after["root_position_xyz"][robot][0])
                    - float(before["root_position_xyz"][robot][0]),
                    float(after["root_position_xyz"][robot][1])
                    - float(before["root_position_xyz"][robot][1]),
                )
                for before, after in zip(frames, frames[1:])
                for robot in range(4)
            ),
            default=0.0,
        )
        checks.update(
            {
                "smooth_presentation_steps": (
                    maximum_frame_step_m <= 0.14
                    and math.isclose(
                        maximum_frame_step_m,
                        float(summary.get("metrics", {}).get("max_presentation_step_m", -1.0)),
                        rel_tol=0.0,
                        abs_tol=1e-5,
                    )
                ),
                "presentation_pose_writes_separate": (
                    summary.get("counts", {}).get("presentation_pose_batches", 0) > 0
                    and summary.get("counts", {}).get("presentation_pose_writes")
                    == 4 * summary.get("counts", {}).get("presentation_pose_batches", 0)
                    and summary.get("runtime_counts", {}).get(
                        "presentation_only_root_pose_writes"
                    )
                    == summary.get("counts", {}).get("presentation_pose_writes")
                ),
                "presentation_frames_declared": any(
                    row.get("presentation_phase") == "interpolated_ideal_path"
                    for row in frames
                ),
            }
        )
    status = "PASS" if all(checks.values()) else "FAIL"
    report = {
        "schema_version": "terra083-checkpoint-recording-verification-v2",
        "status": status,
        "classification": classification,
        "result_root": result_root.as_posix(),
        "checks": checks,
        "video_metadata": {
            "codec": codec,
            "size": video_size,
            "fps": video_fps,
            "duration_s": video_duration,
        },
        "counts": {"decisions": len(decisions), "unique_frames": len(frames)},
        "maximum_frame_step_m": (
            maximum_frame_step_m if smooth_ideal_path else None
        ),
    }
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return 0 if status == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
