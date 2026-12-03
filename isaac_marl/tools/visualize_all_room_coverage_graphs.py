"""Plot the TERRA-085 room objective and TERRA-084 smooth replay evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_data(room_summary_path: Path, recording_root: Path) -> dict:
    room_summary = _load_json(room_summary_path)
    recording_summary = _load_json(recording_root / "summary.json")
    decisions = _load_jsonl(recording_root / "decisions.jsonl")
    frames = _load_jsonl(recording_root / "frame_trace.jsonl")
    partition = room_summary["partition"]
    counts = [int(value) for value in partition["cell_counts"]]
    names = [str(value) for value in partition["room_names"]]
    total = int(partition["reachable_cells"])
    areas = [value * float(partition["cell_m"]) ** 2 for value in counts]
    global_weights = [value / total for value in counts]
    balanced_weights = [1.0 / len(counts)] * len(counts)
    missing_cells = [int(math.ceil(0.02 * value)) for value in counts]
    counterexample_global = [(total - value) / total for value in missing_cells]
    counterexample_min_room = [
        (count - missing) / count for count, missing in zip(counts, missing_cells)
    ]
    coverage = [float(decisions[0]["coverage_before"])] + [
        float(row["coverage_after"]) for row in decisions
    ]
    decision_axis = list(range(len(coverage)))
    positions = np.asarray(
        [[robot[:2] for robot in row["root_position_xyz"]] for row in frames],
        dtype=np.float64,
    )
    displacements = np.zeros((len(frames), 4), dtype=np.float64)
    displacements[1:] = np.linalg.norm(positions[1:] - positions[:-1], axis=2)
    video_time_s = np.arange(len(frames), dtype=np.float64) / 30.0
    return {
        "room_names": names,
        "room_cell_counts": counts,
        "room_areas_m2": areas,
        "global_reward_weights": global_weights,
        "balanced_reward_weights": balanced_weights,
        "counterexample_missing_cells": missing_cells,
        "counterexample_global_coverage": counterexample_global,
        "counterexample_min_room_coverage": counterexample_min_room,
        "decision_axis": decision_axis,
        "historical_global_coverage": coverage,
        "trajectory_xy": positions.tolist(),
        "video_time_s": video_time_s.tolist(),
        "frame_displacement_m": displacements.tolist(),
        "max_frame_displacement_m": float(displacements.max()),
        "frame_displacement_gate_m": 0.14,
        "recording_id": recording_summary["recording_id"],
        "recording_schema": recording_summary["schema_version"],
        "room_annotation_id": partition["annotation_id"],
        "room_labels_sha256": partition["labels_sha256"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--room-summary", required=True)
    parser.add_argument("--recording-root", required=True)
    parser.add_argument("--output-root", required=True)
    args = parser.parse_args(argv)
    room_summary_path = Path(args.room_summary).resolve(strict=True)
    recording_root = Path(args.recording_root).resolve(strict=True)
    output_root = Path(args.output_root).resolve(strict=False)
    if output_root.exists():
        raise RuntimeError("output root already exists")
    output_root.mkdir(parents=True)
    data = _source_data(room_summary_path, recording_root)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = [f"R{index + 1}" for index in range(8)]
    colors = plt.get_cmap("tab10").colors[:8]
    figure, axes = plt.subplots(2, 2, figsize=(16, 11), constrained_layout=True)
    axis = axes[0, 0]
    bars = axis.bar(labels, data["room_areas_m2"], color=colors)
    axis.set_title("Declared region area")
    axis.set_ylabel("reachable free area [m²]")
    axis.set_xlabel("coverage region")
    axis.bar_label(bars, fmt="%.2f", padding=3, fontsize=8)
    axis.grid(axis="y", alpha=0.2)

    axis = axes[0, 1]
    x = np.arange(8)
    width = 0.36
    axis.bar(
        x - width / 2,
        np.asarray(data["global_reward_weights"]) * 100.0,
        width,
        label="legacy global-area weight",
    )
    axis.bar(
        x + width / 2,
        np.asarray(data["balanced_reward_weights"]) * 100.0,
        width,
        label="TERRA-085 balanced weight",
    )
    axis.set_title("Reward weight by region")
    axis.set_ylabel("objective weight [%]")
    axis.set_xlabel("coverage region")
    axis.set_xticks(x, labels)
    axis.legend()
    axis.grid(axis="y", alpha=0.2)

    axis = axes[1, 0]
    axis.plot(
        labels,
        data["counterexample_global_coverage"],
        marker="o",
        label="global coverage",
    )
    axis.plot(
        labels,
        data["counterexample_min_room_coverage"],
        marker="s",
        label="minimum region coverage",
    )
    axis.axhline(0.99, color="black", linestyle="--", linewidth=1, label="success threshold 0.99")
    axis.set_title("2% left unknown in exactly one region")
    axis.set_ylabel("coverage")
    axis.set_xlabel("region containing the unknown cells")
    axis.set_ylim(0.975, 1.001)
    axis.legend()
    axis.grid(alpha=0.2)

    axis = axes[1, 1]
    axis.plot(
        data["decision_axis"],
        data["historical_global_coverage"],
        marker="o",
        label="TERRA-078 VA027 global coverage",
    )
    axis.axhline(0.99, color="black", linestyle="--", linewidth=1, label="all-room threshold")
    axis.set_title("Historical replay coverage (not TERRA-085 training)")
    axis.set_ylabel("global coverage")
    axis.set_xlabel("decision boundary")
    axis.set_xticks(data["decision_axis"])
    axis.set_ylim(0.48, 1.01)
    axis.legend()
    axis.grid(alpha=0.2)
    objective_png = output_root / "all_room_objective_graphs.png"
    figure.savefig(objective_png, dpi=150)
    plt.close(figure)

    positions = np.asarray(data["trajectory_xy"], dtype=np.float64)
    displacements = np.asarray(data["frame_displacement_m"], dtype=np.float64)
    times = np.asarray(data["video_time_s"], dtype=np.float64)
    figure, axes = plt.subplots(1, 2, figsize=(16, 7), constrained_layout=True)
    for robot in range(4):
        axes[0].plot(positions[:, robot, 0], positions[:, robot, 1], label=f"robot {robot}")
        axes[0].scatter(
            positions[0, robot, 0], positions[0, robot, 1], marker="o", s=30,
        )
        axes[0].scatter(
            positions[-1, robot, 0], positions[-1, robot, 1], marker="x", s=45,
        )
        axes[1].plot(times, displacements[:, robot], label=f"robot {robot}", linewidth=1)
    axes[0].set_title("Smooth presentation trajectory")
    axes[0].set_xlabel("world x [m]")
    axes[0].set_ylabel("world y [m]")
    axes[0].set_aspect("equal", adjustable="box")
    axes[0].grid(alpha=0.2)
    axes[0].legend()
    axes[1].axhline(
        data["frame_displacement_gate_m"], color="black", linestyle="--", linewidth=1,
        label="0.14 m gate",
    )
    axes[1].set_title(
        f"Per-frame displacement (max {data['max_frame_displacement_m']:.6f} m)"
    )
    axes[1].set_xlabel("encoded video time [s]")
    axes[1].set_ylabel("frame-to-frame displacement [m]")
    axes[1].grid(alpha=0.2)
    axes[1].legend()
    motion_png = output_root / "smooth_replay_motion_graphs.png"
    figure.savefig(motion_png, dpi=150)
    plt.close(figure)

    source_files = {
        "room_summary.json": room_summary_path,
        "recording_summary.json": recording_root / "summary.json",
        "decisions.jsonl": recording_root / "decisions.jsonl",
        "frame_trace.jsonl": recording_root / "frame_trace.jsonl",
    }
    summary = {
        "schema_version": "terra086-all-room-coverage-graphs-v1",
        "status": "PASS",
        "caution": (
            "No TERRA-085 training exists. The decision coverage curve is historical TERRA-078 "
            "VA027 replay evidence; room objective plots are contract/counterexample diagnostics."
        ),
        "sources": {
            name: {"path": path.as_posix(), "bytes": path.stat().st_size, "sha256": _sha256(path)}
            for name, path in source_files.items()
        },
        "data": data,
        "artifacts": {
            path.name: {"bytes": path.stat().st_size, "sha256": _sha256(path)}
            for path in (objective_png, motion_png)
        },
    }
    summary_path = output_root / "summary.json"
    summary_path.write_text(
        json.dumps(summary, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    manifest = {
        "schema_version": "terra086-all-room-coverage-graphs-manifest-v1",
        "artifacts": {
            path.name: {"bytes": path.stat().st_size, "sha256": _sha256(path)}
            for path in (objective_png, motion_png, summary_path)
        },
    }
    (output_root / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"status": "PASS", "output_root": output_root.as_posix()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
