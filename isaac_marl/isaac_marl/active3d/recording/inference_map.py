"""Render the exact merged occupancy used at an inference decision.

The policy consumes one shared four-channel map, not one independently maintained map per robot.
The four robot panels rendered here are explicitly robot-centric crops of that same merged belief.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np


class InferenceMapVisualizationError(ValueError):
    """Raised when an inference-map frame would misrepresent its source tensors."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def render_inference_map(
    output_path: str | Path,
    *,
    belief: np.ndarray,
    origin_xy: Sequence[float],
    cell_m: float,
    robot_xy: np.ndarray,
    robot_yaw_rad: np.ndarray,
    candidate_world_xy: np.ndarray,
    candidate_slot_mask: np.ndarray,
    selected_paths: Sequence[Sequence[tuple[int, int]] | None],
    selected_goals_xy: Sequence[Sequence[float] | None],
    selected_actions: Sequence[int],
    decision_index: int,
    coverage: float,
    local_radius_m: float = 5.0,
) -> dict[str, Any]:
    """Persist one full-map plus four robot-centric inference views as a PNG."""

    path = Path(output_path).resolve(strict=False)
    if path.suffix.lower() != ".png" or not path.parent.is_dir() or path.exists():
        raise InferenceMapVisualizationError("output must be a new PNG in an existing directory")
    grid = np.asarray(belief, dtype=np.int8)
    if grid.ndim != 2 or grid.size == 0 or not np.isin(grid, (-1, 0, 1)).all():
        raise InferenceMapVisualizationError("belief must be a non-empty {-1,0,1} grid")
    robots = np.asarray(robot_xy, dtype=np.float64)
    yaws = np.asarray(robot_yaw_rad, dtype=np.float64)
    candidates = np.asarray(candidate_world_xy, dtype=np.float64)
    slots = np.asarray(candidate_slot_mask, dtype=np.bool_)
    robot_count = int(robots.shape[0])
    if robots.ndim != 2 or robots.shape[1] != 2 or yaws.shape != (robot_count,):
        raise InferenceMapVisualizationError("robot poses must be (R,2) and (R,)")
    if candidates.ndim != 2 or candidates.shape[1] != 2 or slots.shape != (candidates.shape[0],):
        raise InferenceMapVisualizationError("candidate positions/mask shapes disagree")
    if not (
        len(selected_paths)
        == len(selected_goals_xy)
        == len(selected_actions)
        == robot_count
        == 4
    ):
        raise InferenceMapVisualizationError("visualization requires four aligned robot selections")
    values = [float(origin_xy[0]), float(origin_xy[1]), float(cell_m), float(local_radius_m), float(coverage)]
    if not all(math.isfinite(value) for value in values) or cell_m <= 0 or local_radius_m <= 0:
        raise InferenceMapVisualizationError("map geometry and coverage must be finite and positive")
    if not 0.0 <= coverage <= 1.0 or not np.isfinite(robots).all() or not np.isfinite(yaws).all():
        raise InferenceMapVisualizationError("poses and coverage are outside the visualization contract")

    unknown_path_cells = 0
    occupied_path_cells = 0
    path_world: list[np.ndarray | None] = []
    for selected in selected_paths:
        if selected is None:
            path_world.append(None)
            continue
        cells = tuple((int(row), int(col)) for row, col in selected)
        points = []
        for row, col in cells:
            if not (0 <= row < grid.shape[0] and 0 <= col < grid.shape[1]):
                raise InferenceMapVisualizationError("selected path contains an out-of-grid cell")
            unknown_path_cells += int(grid[row, col] == -1)
            occupied_path_cells += int(grid[row, col] == 1)
            points.append(
                (float(origin_xy[0]) + (col + 0.5) * cell_m,
                 float(origin_xy[1]) + (row + 0.5) * cell_m)
            )
        path_world.append(np.asarray(points, dtype=np.float64))
    if unknown_path_cells or occupied_path_cells:
        raise InferenceMapVisualizationError("selected BFS path is not entirely current FREE belief")

    import matplotlib

    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap

    display = np.zeros_like(grid, dtype=np.int8)
    display[grid == -1] = 0
    display[grid == 0] = 1
    display[grid == 1] = 2
    extent = (
        float(origin_xy[0]),
        float(origin_xy[0]) + grid.shape[1] * cell_m,
        float(origin_xy[1]),
        float(origin_xy[1]) + grid.shape[0] * cell_m,
    )
    colors = ["#72777f", "#f6f7f8", "#17191c"]
    robot_colors = ["#e63946", "#2a9d8f", "#3a86ff", "#ff9f1c"]

    def draw_map(axis: Any, *, focus_robot: int | None) -> None:
        axis.imshow(
            display,
            origin="lower",
            extent=extent,
            interpolation="nearest",
            cmap=ListedColormap(colors),
            vmin=0,
            vmax=2,
            rasterized=True,
        )
        if bool(slots.any()):
            active = candidates[slots]
            axis.scatter(active[:, 0], active[:, 1], s=11, c="#ffe66d", edgecolors="#665c00", linewidths=0.35, label="frontier candidates")
        for robot in range(robot_count):
            route = path_world[robot]
            if route is not None and route.size:
                axis.plot(route[:, 0], route[:, 1], color=robot_colors[robot], linewidth=2.0, alpha=0.9)
            goal = selected_goals_xy[robot]
            if goal is not None:
                axis.scatter([float(goal[0])], [float(goal[1])], marker="*", s=95, c=robot_colors[robot], edgecolors="black", linewidths=0.5)
            x, y = robots[robot]
            axis.scatter([x], [y], s=46, c=robot_colors[robot], edgecolors="black", linewidths=0.6, zorder=5)
            axis.arrow(x, y, 0.45 * math.cos(yaws[robot]), 0.45 * math.sin(yaws[robot]), width=0.025, color=robot_colors[robot], zorder=5)
        axis.set_aspect("equal", adjustable="box")
        axis.grid(False)
        if focus_robot is None:
            axis.set_title("Policy input: shared merged belief")
        else:
            x, y = robots[focus_robot]
            axis.set_xlim(x - local_radius_m, x + local_radius_m)
            axis.set_ylim(y - local_radius_m, y + local_radius_m)
            axis.set_title(f"Robot {focus_robot} crop of shared belief")

    figure, axes = plt.subplots(2, 3, figsize=(15, 9), constrained_layout=True)
    draw_map(axes[0, 0], focus_robot=None)
    axes[0, 0].set_xlabel("world x [m]")
    axes[0, 0].set_ylabel("world y [m]")
    axes[1, 0].axis("off")
    counts = {name: int(np.count_nonzero(grid == value)) for name, value in (("unknown", -1), ("free", 0), ("occupied", 1))}
    axes[1, 0].text(
        0.02,
        0.98,
        "INFERENCE MAP CONTRACT\n\n"
        "one shared merged belief\n"
        "robot panels are centered crops\n\n"
        f"decision: {decision_index}\ncoverage: {coverage:.4f}\n"
        f"UNKNOWN/FREE/OCC: {counts['unknown']}/{counts['free']}/{counts['occupied']}\n"
        f"actions: {[int(value) for value in selected_actions]}\n"
        f"selected-path UNKNOWN/OCC: {unknown_path_cells}/{occupied_path_cells}",
        va="top",
        ha="left",
        family="monospace",
        fontsize=11,
    )
    for robot, axis in enumerate((axes[0, 1], axes[0, 2], axes[1, 1], axes[1, 2])):
        draw_map(axis, focus_robot=robot)
    figure.suptitle("Exact-matching inference: current map, goals and FREE-only BFS paths", fontsize=15)
    figure.savefig(path, dpi=120, format="png", metadata={"Software": "isaac_marl inference-map renderer"})
    plt.close(figure)
    return {
        "decision_index": int(decision_index),
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": _sha256(path),
        "width": 1800,
        "height": 1080,
        "semantic_contract": "robot_centric_crops_of_shared_merged_belief",
        "belief_counts": counts,
        "selected_path_unknown_cells": unknown_path_cells,
        "selected_path_occupied_cells": occupied_path_cells,
    }


__all__ = ["InferenceMapVisualizationError", "render_inference_map"]
