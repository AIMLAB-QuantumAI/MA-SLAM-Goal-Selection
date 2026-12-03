"""Render a detailed, immutable visualization bundle from one completed Isaac3D joint-Q run."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


FIGURES = (
    "coverage_and_return_curves.png",
    "held_out_coverage_distribution_ecdf.png",
    "success_action_option_summary.png",
    "ideal_path_motion.png",
    "optimizer_diagnostics.png",
)


def _reject(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value}")


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject)
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def _jsonl(path: Path) -> list[dict[str, Any]]:
    rows = [
        json.loads(line, parse_constant=_reject)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"JSONL rows must be objects: {path}")
    return rows


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _safe_output_root(
    repository_root: Path,
    run_root: Path,
    validation_root: Path,
    output_root: Path,
) -> Path:
    repository_root = repository_root.resolve(strict=True)
    run_root = run_root.resolve(strict=True)
    validation_root = validation_root.resolve(strict=True)
    output_root = output_root.resolve(strict=False)
    vendor_root = (repository_root / "environment").resolve(strict=True)
    allowed_root = (repository_root / "results" / "active_exploration").resolve(strict=True)
    if not _relative_to(output_root, allowed_root):
        raise ValueError("output root must be under results/active_exploration")
    if _relative_to(output_root, vendor_root):
        raise ValueError("output root may not enter environment/**")
    if _relative_to(output_root, run_root) or _relative_to(output_root, validation_root):
        raise ValueError("output root may not mutate completed source artifacts")
    if output_root.exists():
        raise FileExistsError(f"refusing to overwrite output root: {output_root}")
    return output_root


def _verify_manifest(root: Path) -> dict[str, Any]:
    manifest_path = root / "manifest.json"
    manifest = _json(manifest_path)
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        raise ValueError(f"invalid source manifest: {manifest_path}")
    for name, declared in artifacts.items():
        path = root / name
        if not path.is_file():
            raise FileNotFoundError(f"missing declared source artifact: {path}")
        if path.stat().st_size != int(declared["bytes"]) or _sha256(path) != declared["sha256"]:
            raise ValueError(f"source manifest mismatch: {path}")
    return manifest


def _stats(values: Iterable[float]) -> dict[str, float | int]:
    array = np.asarray(list(values), dtype=float)
    if array.size == 0 or not np.isfinite(array).all():
        raise ValueError("statistics require non-empty finite values")
    return {
        "count": int(array.size),
        "mean": float(np.mean(array)),
        "std": float(np.std(array)),
        "min": float(np.min(array)),
        "median": float(np.median(array)),
        "p90": float(np.quantile(array, 0.9)),
        "max": float(np.max(array)),
    }


def _rolling(values: np.ndarray, window: int) -> np.ndarray:
    if window <= 0:
        raise ValueError("rolling window must be positive")
    if values.size == 0:
        return values.copy()
    result = np.empty_like(values, dtype=float)
    cumulative = np.cumsum(np.insert(values.astype(float), 0, 0.0))
    for index in range(values.size):
        start = max(0, index + 1 - window)
        result[index] = (cumulative[index + 1] - cumulative[start]) / (index + 1 - start)
    return result


def _episode_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    coverage = np.asarray([row["final_coverage"] for row in rows], dtype=float)
    return {
        "count": len(rows),
        "final_coverage": _stats(coverage),
        "coverage_ge_0_80": int(np.sum(coverage >= 0.80)),
        "coverage_ge_0_99": int(np.sum(coverage >= 0.99)),
        "success_rate_0_99": float(np.mean(coverage >= 0.99)),
        "episode_return_m2": _stats(row["episode_return_m2"] for row in rows),
        "coverage_gain": _stats(row["coverage_gain"] for row in rows),
        "elapsed_s": _stats(row["episode_elapsed_s"] for row in rows),
        "decisions": _stats(row["episode_decisions"] for row in rows),
        "end_reasons": {
            reason: sum(row["end_reason"] == reason for row in rows)
            for reason in sorted({str(row["end_reason"]) for row in rows})
        },
    }


def _decision_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    actions = [int(action) for row in rows for action in row["external_actions"]]
    statuses = [str(status) for row in rows for status in row["option_status"]]
    lengths = [float(value) for row in rows for value in row["path_length_m"]]
    non_idle_lengths = [value for value in lengths if value > 0.0]
    distances = [float(value) for row in rows for value in row["path_distance_travelled_m"]]
    travel_times = [float(value) for row in rows for value in row["path_travel_time_s"]]
    return {
        "decisions": len(rows),
        "robot_actions": len(actions),
        "idle_actions": sum(action == 32 for action in actions),
        "idle_action_rate": sum(action == 32 for action in actions) / len(actions),
        "all_idle_decisions": sum(all(action == 32 for action in row["external_actions"]) for row in rows),
        "any_idle_decisions": sum(any(action == 32 for action in row["external_actions"]) for row in rows),
        "option_status": {name: statuses.count(name) for name in sorted(set(statuses))},
        "option_duration_s": _stats(row["option_duration_s"] for row in rows),
        "path_length_all_m": _stats(lengths),
        "path_length_non_idle_m": _stats(non_idle_lengths),
        "path_distance_total_m": float(sum(distances)),
        "path_time_total_s": float(sum(travel_times)),
        "selected_joint_q": _stats(row["selected_joint_q"] for row in rows),
        "ideal_pose_update_decisions": sum(bool(row["ideal_pose_update_applied"]) for row in rows),
        "nonzero_wheel_target_decisions": sum(bool(row["nonzero_wheel_target"]) for row in rows),
        "control_intervals_total": sum(int(row["control_intervals"]) for row in rows),
        "unknown_path_cells_total": sum(int(row["selected_path_unknown_cells"]) for row in rows),
        "occupied_path_cells_total": sum(int(row["selected_path_occupied_cells"]) for row in rows),
        "maximum_distance_time_error": max(abs(a - b) for a, b in zip(distances, travel_times)),
    }


def _update_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    keys = (
        "loss",
        "predicted_joint_q_mean",
        "td_target_mean",
        "td_error_abs_mean",
        "td_error_mean",
        "next_max_joint_q_mean",
        "next_selector_joint_q_mean",
        "grad_norm_pre_clip",
        "grad_norm_post_clip",
    )
    first = rows[:500]
    last = rows[-500:]
    return {
        "count": len(rows),
        "clip_hits": sum(bool(row["clip_hit"]) for row in rows),
        "clip_rate": sum(bool(row["clip_hit"]) for row in rows) / len(rows),
        "target_syncs": sum(bool(row["target_synced_this_update"]) for row in rows),
        "all": {key: _stats(row[key] for row in rows) for key in keys},
        "first_500": {key: _stats(row[key] for row in first) for key in keys},
        "last_500": {key: _stats(row[key] for row in last) for key in keys},
    }


def _save(fig: plt.Figure, path: Path) -> None:
    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _plot_coverage_return(
    output: Path,
    train_episodes: list[dict[str, Any]],
    held_out_episodes: list[dict[str, Any]],
) -> None:
    train_x = np.arange(1, len(train_episodes) + 1)
    val_x = np.arange(1, len(held_out_episodes) + 1)
    train_cov = np.asarray([row["final_coverage"] for row in train_episodes])
    train_ret = np.asarray([row["episode_return_m2"] for row in train_episodes])
    val_cov = np.asarray([row["final_coverage"] for row in held_out_episodes])
    val_ret = np.asarray([row["episode_return_m2"] for row in held_out_episodes])
    fig, axes = plt.subplots(2, 2, figsize=(13, 8), constrained_layout=True)
    axes[0, 0].plot(train_x, train_cov, color="#8da0ae", alpha=0.45, linewidth=0.8, label="episode")
    axes[0, 0].plot(train_x, _rolling(train_cov, 20), color="#176b87", linewidth=2, label="20-episode mean")
    axes[0, 0].axhline(0.80, color="#e07a1f", linestyle="--", label="mean gate 0.80")
    axes[0, 0].axhline(0.99, color="#b12a2a", linestyle=":", label="success 0.99")
    axes[0, 0].set(title="Training final coverage", xlabel="Training scenario", ylabel="Coverage", ylim=(0.65, 1.01))
    axes[0, 0].legend(fontsize=8)
    axes[0, 1].plot(val_x, val_cov, color="#287d8e", marker="o", markersize=3, linewidth=0.9)
    axes[0, 1].axhline(float(np.mean(val_cov)), color="#176b87", linestyle="--", label=f"mean={np.mean(val_cov):.4f}")
    axes[0, 1].axhline(0.80, color="#e07a1f", linestyle="--", label="gate 0.80")
    axes[0, 1].axhline(0.99, color="#b12a2a", linestyle=":", label="success 0.99")
    axes[0, 1].set(title="Held-out final coverage", xlabel="Held-out scenario", ylabel="Coverage", ylim=(0.80, 1.01))
    axes[0, 1].legend(fontsize=8)
    axes[1, 0].plot(train_x, train_ret, color="#c2a46d", alpha=0.4, linewidth=0.8)
    axes[1, 0].plot(train_x, _rolling(train_ret, 20), color="#a55d00", linewidth=2, label="20-episode mean")
    axes[1, 0].set(title="Training episode return", xlabel="Training scenario", ylabel="Known-free area reward (m²)")
    axes[1, 0].legend(fontsize=8)
    axes[1, 1].plot(val_x, val_ret, color="#8c5a9e", marker="o", markersize=3, linewidth=0.9)
    axes[1, 1].axhline(float(np.mean(val_ret)), color="#5f3572", linestyle="--", label=f"mean={np.mean(val_ret):.2f} m²")
    axes[1, 1].set(title="Held-out episode return", xlabel="Held-out scenario", ylabel="Known-free area reward (m²)")
    axes[1, 1].legend(fontsize=8)
    fig.suptitle("TERRA-078 ideal-path Double DQN — coverage and return")
    _save(fig, output)


def _plot_held_out_distribution(output: Path, held_out_episodes: list[dict[str, Any]]) -> None:
    coverage = np.asarray([row["final_coverage"] for row in held_out_episodes])
    ordered = np.sort(coverage)
    ecdf = np.arange(1, ordered.size + 1) / ordered.size
    fig, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    axes[0].hist(coverage, bins=np.linspace(0.80, 1.0, 17), color="#287d8e", edgecolor="white")
    axes[0].axvline(0.80, color="#e07a1f", linestyle="--", label="mean gate 0.80")
    axes[0].axvline(0.99, color="#b12a2a", linestyle=":", label="success 0.99")
    axes[0].axvline(float(np.mean(coverage)), color="#176b87", linewidth=2, label=f"mean={np.mean(coverage):.4f}")
    axes[0].set(title="Held-out coverage distribution", xlabel="Final coverage", ylabel="Scenario count", xlim=(0.80, 1.0))
    axes[0].legend(fontsize=8)
    axes[1].step(ordered, ecdf, where="post", color="#5f3572", linewidth=2)
    axes[1].axvline(0.80, color="#e07a1f", linestyle="--")
    axes[1].axvline(0.99, color="#b12a2a", linestyle=":")
    axes[1].scatter([ordered[-1]], [1.0], color="#b12a2a", zorder=3, label=f">=0.99: {np.sum(coverage >= 0.99)}/{coverage.size}")
    axes[1].set(title="Held-out empirical CDF", xlabel="Final coverage", ylabel="Fraction <= x", xlim=(0.80, 1.0), ylim=(0, 1.03))
    axes[1].legend(fontsize=8, loc="lower right")
    fig.suptitle("TERRA-078 held-out coverage — mean gate passes, 0.99 success remains rare")
    _save(fig, output)


def _plot_action_status(
    output: Path,
    train_episodes: list[dict[str, Any]],
    held_out_episodes: list[dict[str, Any]],
    train_decisions: list[dict[str, Any]],
    held_out_decisions: list[dict[str, Any]],
) -> None:
    phases = ("Train", "Held-out")
    episodes = (train_episodes, held_out_episodes)
    decisions = (train_decisions, held_out_decisions)
    success80 = [100 * np.mean([row["final_coverage"] >= 0.80 for row in rows]) for rows in episodes]
    success99 = [100 * np.mean([row["final_coverage"] >= 0.99 for row in rows]) for rows in episodes]
    idle = [100 * np.mean([action == 32 for row in rows for action in row["external_actions"]]) for rows in decisions]
    all_idle = [100 * np.mean([all(action == 32 for action in row["external_actions"]) for row in rows]) for rows in decisions]
    statuses = ("arrived", "idle", "timed_out")
    status_rates = []
    for rows in decisions:
        values = [status for row in rows for status in row["option_status"]]
        status_rates.append([100 * values.count(name) / len(values) for name in statuses])
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    x = np.arange(2)
    width = 0.36
    axes[0, 0].bar(x - width / 2, success80, width, label=">=0.80", color="#287d8e")
    axes[0, 0].bar(x + width / 2, success99, width, label=">=0.99", color="#b12a2a")
    axes[0, 0].set(title="Episode coverage thresholds", ylabel="Episodes (%)", xticks=x, xticklabels=phases, ylim=(0, 105))
    axes[0, 0].legend(fontsize=8)
    axes[0, 1].bar(x, [100 - value for value in idle], label="Non-IDLE", color="#287d8e")
    axes[0, 1].bar(x, idle, bottom=[100 - value for value in idle], label="IDLE", color="#b6a06e")
    axes[0, 1].set(title="Robot action allocation", ylabel="Robot actions (%)", xticks=x, xticklabels=phases, ylim=(0, 100))
    axes[0, 1].legend(fontsize=8)
    bottom = np.zeros(2)
    colors = ("#287d8e", "#b6a06e", "#b12a2a")
    for index, name in enumerate(statuses):
        values = [row[index] for row in status_rates]
        axes[1, 0].bar(x, values, bottom=bottom, label=name, color=colors[index])
        bottom += values
    axes[1, 0].set(title="Robot-option status", ylabel="Robot options (%)", xticks=x, xticklabels=phases, ylim=(0, 100))
    axes[1, 0].legend(fontsize=8)
    axes[1, 1].bar(x, all_idle, color="#8c5a9e")
    for index, value in enumerate(all_idle):
        axes[1, 1].text(index, value + 2, f"{value:.1f}%", ha="center")
    axes[1, 1].set(title="All-IDLE decisions", ylabel="Decisions (%)", xticks=x, xticklabels=phases, ylim=(0, 105))
    fig.suptitle("TERRA-078 success, IDLE and option-status summary")
    _save(fig, output)


def _plot_motion(
    output: Path,
    train_episodes: list[dict[str, Any]],
    held_out_episodes: list[dict[str, Any]],
    train_decisions: list[dict[str, Any]],
    held_out_decisions: list[dict[str, Any]],
) -> None:
    train_lengths = np.asarray([value for row in train_decisions for value in row["path_length_m"] if value > 0])
    val_lengths = np.asarray([value for row in held_out_decisions for value in row["path_length_m"] if value > 0])
    train_duration = np.asarray([row["option_duration_s"] for row in train_decisions])
    val_duration = np.asarray([row["option_duration_s"] for row in held_out_decisions])
    train_distance = np.asarray([sum(row["cumulative_distance_m"]) for row in train_episodes])
    val_distance = np.asarray([sum(row["cumulative_distance_m"]) for row in held_out_episodes])
    val_gain = np.asarray([row["coverage_gain"] for row in held_out_episodes])
    val_final = np.asarray([row["final_coverage"] for row in held_out_episodes])
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    bins = np.linspace(0, 18.1, 19)
    axes[0, 0].hist(train_lengths, bins=bins, density=True, histtype="step", linewidth=2, label="Train")
    axes[0, 0].hist(val_lengths, bins=bins, density=True, histtype="step", linewidth=2, label="Held-out")
    axes[0, 0].set(title="Non-IDLE BFS path length", xlabel="Path length (m)", ylabel="Density")
    axes[0, 0].legend(fontsize=8)
    axes[0, 1].hist(train_duration, bins=bins, density=True, histtype="step", linewidth=2, label="Train")
    axes[0, 1].hist(val_duration, bins=bins, density=True, histtype="step", linewidth=2, label="Held-out")
    axes[0, 1].set(title="High-level option duration", xlabel="Simulated time (s)", ylabel="Density")
    axes[0, 1].legend(fontsize=8)
    scatter = axes[1, 0].scatter(val_distance, val_gain, c=val_final, cmap="viridis", s=35)
    axes[1, 0].set(title="Held-out travel vs coverage gain", xlabel="Team BFS distance (m)", ylabel="Coverage gain")
    fig.colorbar(scatter, ax=axes[1, 0], label="Final coverage")
    axes[1, 1].boxplot([train_distance, val_distance], tick_labels=["Train", "Held-out"], showfliers=True)
    axes[1, 1].set(title="Team BFS travel per episode", ylabel="Cumulative distance (m)")
    fig.suptitle("TERRA-078 ideal-path distance and simulated time")
    _save(fig, output)


def _plot_optimizer(output: Path, updates: list[dict[str, Any]]) -> None:
    x = np.arange(1, len(updates) + 1)
    loss = np.asarray([row["loss"] for row in updates])
    predicted = np.asarray([row["predicted_joint_q_mean"] for row in updates])
    target = np.asarray([row["td_target_mean"] for row in updates])
    next_selector = np.asarray([row["next_selector_joint_q_mean"] for row in updates])
    next_eval = np.asarray([row["next_max_joint_q_mean"] for row in updates])
    td_abs = np.asarray([row["td_error_abs_mean"] for row in updates])
    td_signed = np.asarray([row["td_error_mean"] for row in updates])
    grad_pre = np.asarray([row["grad_norm_pre_clip"] for row in updates])
    grad_post = np.asarray([row["grad_norm_post_clip"] for row in updates])
    clip = np.asarray([float(row["clip_hit"]) for row in updates])
    epsilon = np.asarray([row["epsilon"] for row in updates])
    fig, axes = plt.subplots(3, 2, figsize=(13, 11), constrained_layout=True)
    axes[0, 0].plot(x, loss, color="#aeb8c2", alpha=0.35, linewidth=0.6)
    axes[0, 0].plot(x, _rolling(loss, 50), color="#b12a2a", linewidth=1.8, label="50-update mean")
    axes[0, 0].set(title="TD loss", xlabel="Optimizer update", ylabel="Loss")
    axes[0, 0].legend(fontsize=8)
    axes[0, 1].plot(x, _rolling(predicted, 50), label="Predicted joint Q", linewidth=1.6)
    axes[0, 1].plot(x, _rolling(target, 50), label="TD target", linewidth=1.6)
    axes[0, 1].set(title="Q and target scale", xlabel="Optimizer update", ylabel="Mean joint value")
    axes[0, 1].legend(fontsize=8)
    axes[1, 0].plot(x, _rolling(td_abs, 50), label="Absolute TD error", linewidth=1.6)
    axes[1, 0].plot(x, _rolling(np.abs(td_signed), 50), label="|Signed mean TD|", linewidth=1.3)
    axes[1, 0].set(title="TD error", xlabel="Optimizer update", ylabel="Error magnitude")
    axes[1, 0].legend(fontsize=8)
    axes[1, 1].plot(x, _rolling(next_selector, 50), label="Online selector Q", linewidth=1.6)
    axes[1, 1].plot(x, _rolling(next_eval, 50), label="Target evaluator Q", linewidth=1.6)
    axes[1, 1].set(title="Double-DQN next matching values", xlabel="Optimizer update", ylabel="Mean joint Q")
    axes[1, 1].legend(fontsize=8)
    axes[2, 0].plot(x, grad_pre, color="#e07a1f", alpha=0.45, linewidth=0.6, label="Raw norm")
    axes[2, 0].plot(x, _rolling(grad_pre, 50), color="#a55d00", linewidth=1.8, label="Raw 50-update mean")
    axes[2, 0].plot(x, grad_post, color="#b12a2a", linewidth=0.8, label="Post-clip")
    axes[2, 0].axhline(10.0, color="#2f3133", linestyle="--", label="Clip=10")
    axes[2, 0].set_yscale("log")
    axes[2, 0].set(title="Gradient clipping pressure", xlabel="Optimizer update", ylabel="Global norm (log)")
    axes[2, 0].legend(fontsize=8)
    axes[2, 1].plot(x, _rolling(clip, 50), label="Clip-hit rate", linewidth=1.8)
    axes[2, 1].plot(x, epsilon, label="Epsilon", linewidth=1.4)
    axes[2, 1].set(title="Clip saturation and exploration", xlabel="Optimizer update", ylabel="Fraction", ylim=(-0.02, 1.02))
    axes[2, 1].legend(fontsize=8)
    fig.suptitle("TERRA-078 Double-DQN optimizer diagnostics")
    _save(fig, output)


def visualize(
    repository_root: Path,
    run_root: Path,
    validation_root: Path,
    output_root: Path,
) -> dict[str, Any]:
    repository_root = repository_root.resolve(strict=True)
    run_root = run_root.resolve(strict=True)
    validation_root = validation_root.resolve(strict=True)
    output_root = _safe_output_root(repository_root, run_root, validation_root, output_root)
    run_manifest = _verify_manifest(run_root)
    validation_manifest = _verify_manifest(validation_root)
    config = _json(run_root / "config.json")
    run_summary = _json(run_root / "summary.json")
    validation_summary = _json(validation_root / "summary.json")
    if not str(config.get("run_id", "")).startswith("TERRA-078_"):
        raise ValueError("visualizer requires a TERRA-078_* source run")
    if config.get("motion_model", {}).get("name") != "ideal_bfs_path_speed":
        raise ValueError("visualizer requires the ideal-path motion contract")
    if run_summary.get("status") != "PASS" or validation_summary.get("status") != "PASS":
        raise ValueError("source run and validation summaries must both be PASS")

    train_episodes = _jsonl(run_root / "training_episodes.jsonl")
    held_out_episodes = _jsonl(validation_root / "validation_episodes.jsonl")
    train_decisions = _jsonl(run_root / "training_decisions.jsonl")
    held_out_decisions = _jsonl(validation_root / "validation_decisions.jsonl")
    updates = _jsonl(run_root / "updates.jsonl")
    if len(train_episodes) != 240 or len(held_out_episodes) != 60:
        raise ValueError("visualizer requires the complete 240/60 protocol")
    output_root.mkdir(parents=True, exist_ok=False)

    summary = {
        "schema_version": "terra082-isaac3d-full-result-visualization-summary-v1",
        "run_id": config["run_id"],
        "source_motion_model": config["motion_model"],
        "source_algorithm": config["algorithm"],
        "gates": {
            "held_out_mean_coverage": float(np.mean([row["final_coverage"] for row in held_out_episodes])),
            "held_out_mean_coverage_threshold": 0.80,
            "held_out_mean_coverage_pass": bool(np.mean([row["final_coverage"] for row in held_out_episodes]) >= 0.80),
            "episode_success_coverage_threshold": 0.99,
        },
        "training_episodes": _episode_summary(train_episodes),
        "held_out_episodes": _episode_summary(held_out_episodes),
        "training_decisions": _decision_summary(train_decisions),
        "held_out_decisions": _decision_summary(held_out_decisions),
        "optimizer": _update_summary(updates),
        "cautions": [
            "TERRA-078 is an ideal-path kinematic ablation, not physical-navigation evidence.",
            "The 0.80 acceptance gate is a held-out mean, while coverage>=0.99 succeeds in only one held-out episode.",
            "Every optimizer update is gradient-clipped at the configured norm in this source run.",
        ],
    }
    summary_path = output_root / "summary.json"
    with summary_path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(summary, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")

    _plot_coverage_return(output_root / FIGURES[0], train_episodes, held_out_episodes)
    _plot_held_out_distribution(output_root / FIGURES[1], held_out_episodes)
    _plot_action_status(output_root / FIGURES[2], train_episodes, held_out_episodes, train_decisions, held_out_decisions)
    _plot_motion(output_root / FIGURES[3], train_episodes, held_out_episodes, train_decisions, held_out_decisions)
    _plot_optimizer(output_root / FIGURES[4], updates)

    source_names = {
        "run_manifest.json": run_root / "manifest.json",
        "validation_manifest.json": validation_root / "manifest.json",
        "config.json": run_root / "config.json",
        "run_summary.json": run_root / "summary.json",
        "validation_summary.json": validation_root / "summary.json",
        "training_episodes.jsonl": run_root / "training_episodes.jsonl",
        "training_decisions.jsonl": run_root / "training_decisions.jsonl",
        "updates.jsonl": run_root / "updates.jsonl",
        "validation_episodes.jsonl": validation_root / "validation_episodes.jsonl",
        "validation_decisions.jsonl": validation_root / "validation_decisions.jsonl",
    }
    artifact_names = ("summary.json", *FIGURES)
    manifest = {
        "schema_version": "terra082-isaac3d-full-result-visualization-manifest-v1",
        "run_id": config["run_id"],
        "source_manifest_schemas": [run_manifest["schema_version"], validation_manifest["schema_version"]],
        "source_artifacts": {
            name: {"path": path.as_posix(), "bytes": path.stat().st_size, "sha256": _sha256(path)}
            for name, path in source_names.items()
        },
        "artifacts": {
            name: {"bytes": (output_root / name).stat().st_size, "sha256": _sha256(output_root / name)}
            for name in artifact_names
        },
    }
    with (output_root / "manifest.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(manifest, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True)
    parser.add_argument("--run-root", required=True)
    parser.add_argument("--validation-root", required=True)
    parser.add_argument("--output-root", required=True)
    args = parser.parse_args()
    manifest = visualize(
        Path(args.repository_root),
        Path(args.run_root),
        Path(args.validation_root),
        Path(args.output_root),
    )
    print(json.dumps({
        "status": "PASS",
        "run_id": manifest["run_id"],
        "figures": list(FIGURES),
        "output_root": str(Path(args.output_root).resolve()),
    }, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
