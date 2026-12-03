"""Generate the frozen TASK-019 diagnostic figures from persisted artifacts only."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


FIGURE_NAMES = (
    "trajectory_xy.png",
    "coverage_and_known_area.png",
    "goal_distance_and_speed.png",
    "collision_timeline.png",
    "occupancy_frontiers.png",
)
SOURCE_NAMES = (
    "asset_contract.json",
    "decision_trace.jsonl",
    "physics_trace.jsonl",
    "summary.json",
    "diagnostic_arrays.npz",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _save(fig: Any, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def plot_result(result_root: Path) -> dict[str, Any]:
    root = result_root.resolve(strict=True)
    figures = (root / "figures").resolve(strict=True)
    for name in (*SOURCE_NAMES,):
        if not (root / name).is_file():
            raise FileNotFoundError(root / name)
    for name in (*FIGURE_NAMES, "figure_manifest.json"):
        if (figures / name).exists():
            raise FileExistsError(f"refusing to overwrite figure artifact: {figures / name}")

    arrays = np.load(root / "diagnostic_arrays.npz", allow_pickle=False)
    trajectory = arrays["trajectory_xy"]
    time_s = arrays["trajectory_time_s"]
    coverage = arrays["coverage"]
    known_free = arrays["known_free_area_m2"]
    known_occupied = arrays["known_occupied_area_m2"]
    goal_distance = arrays["goal_distance_m"]
    goal_valid = arrays["goal_distance_valid"].astype(bool)
    speed = arrays["speed_mps"]
    contact = arrays["contact_force_norm"]
    belief = arrays["occupancy_belief"]
    frontiers = arrays["frontier_xy"]
    origin = arrays["occupancy_origin_xy"]
    cell = float(arrays["occupancy_cell_m"])

    fig, ax = plt.subplots(figsize=(7.0, 5.5))
    for robot in range(trajectory.shape[1]):
        ax.plot(trajectory[:, robot, 0], trajectory[:, robot, 1], label=f"robot {robot}")
        ax.scatter(trajectory[0, robot, 0], trajectory[0, robot, 1], marker="o", s=28)
        ax.scatter(trajectory[-1, robot, 0], trajectory[-1, robot, 1], marker="x", s=34)
    ax.set(title="Physical root trajectories", xlabel="world x (m)", ylabel="world y (m)")
    ax.set_aspect("equal", adjustable="box")
    ax.grid(True, alpha=0.3)
    ax.legend()
    _save(fig, figures / "trajectory_xy.png")

    decisions = np.arange(coverage.size)
    fig, ax1 = plt.subplots(figsize=(7.0, 4.5))
    ax1.plot(decisions, coverage, marker="o", color="tab:blue", label="coverage")
    ax1.set(xlabel="high-level decision boundary", ylabel="reachable coverage (fraction)")
    ax2 = ax1.twinx()
    ax2.plot(decisions, known_free, marker="s", color="tab:green", label="known free")
    ax2.plot(decisions, known_occupied, marker="^", color="tab:red", label="known occupied")
    ax2.set_ylabel("known area (m²)")
    lines = ax1.lines + ax2.lines
    ax1.legend(lines, [line.get_label() for line in lines], loc="best")
    ax1.grid(True, alpha=0.3)
    ax1.set_title("Raw occupancy coverage and known area")
    _save(fig, figures / "coverage_and_known_area.png")

    control_time = time_s[1 : 1 + goal_distance.shape[0]]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.0, 6.0), sharex=True)
    for robot in range(goal_distance.shape[1]):
        raw_distance = np.where(goal_valid[:, robot], goal_distance[:, robot], np.nan)
        ax1.plot(control_time, raw_distance, label=f"robot {robot}")
        ax2.plot(control_time, speed[:, robot], label=f"robot {robot}")
    ax1.set(ylabel="goal distance (m)", title="Raw goal distance and physical speed")
    ax2.set(xlabel="elapsed control time (s)", ylabel="root speed (m/s)")
    ax1.grid(True, alpha=0.3)
    ax2.grid(True, alpha=0.3)
    ax1.legend(ncol=2)
    _save(fig, figures / "goal_distance_and_speed.png")

    fig, ax = plt.subplots(figsize=(8.0, 4.0))
    for robot in range(contact.shape[1]):
        ax.plot(control_time, contact[:, robot], label=f"robot {robot}")
    ax.set(
        title="Raw base contact-force timeline",
        xlabel="elapsed control time (s)",
        ylabel="contact force norm (N)",
    )
    ax.grid(True, alpha=0.3)
    ax.legend(ncol=2)
    _save(fig, figures / "collision_timeline.png")

    extent = (
        float(origin[0]),
        float(origin[0] + belief.shape[1] * cell),
        float(origin[1]),
        float(origin[1] + belief.shape[0] * cell),
    )
    fig, ax = plt.subplots(figsize=(8.0, 6.0))
    ax.imshow(belief, origin="lower", extent=extent, cmap="gray_r", vmin=-1, vmax=1)
    for decision in range(frontiers.shape[0]):
        ax.scatter(
            frontiers[decision, :, 0],
            frontiers[decision, :, 1],
            s=12,
            alpha=0.65,
            label=f"decision {decision} frontier slots",
        )
    ax.set(title="Final 3D-LiDAR-derived occupancy and frontier slots", xlabel="world x (m)", ylabel="world y (m)")
    ax.set_aspect("equal", adjustable="box")
    if frontiers.shape[0]:
        ax.legend()
    _save(fig, figures / "occupancy_frontiers.png")

    manifest = {
        "schema_version": "task019-isaac3d-figure-manifest-v1",
        "raw_values": True,
        "smoothing": None,
        "source_artifacts": {
            name: {"bytes": (root / name).stat().st_size, "sha256": _sha256(root / name)}
            for name in SOURCE_NAMES
        },
        "figures": {
            name: {"bytes": (figures / name).stat().st_size, "sha256": _sha256(figures / name)}
            for name in FIGURE_NAMES
        },
    }
    with (figures / "figure_manifest.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(manifest, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-root", required=True)
    args = parser.parse_args()
    manifest = plot_result(Path(args.result_root))
    print(json.dumps({"status": "PASS", "figure_count": len(manifest["figures"])}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
