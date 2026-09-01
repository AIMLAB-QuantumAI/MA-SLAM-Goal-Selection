"""Render persisted TERRA-025 training and held-out validation metrics."""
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


FIGURES = ("training_learning_curves.png", "held_out_validation.png")


def _reject(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value}")


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line, parse_constant=_reject) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _rolling(values: np.ndarray, window: int = 20) -> np.ndarray:
    if values.size < window:
        return values.copy()
    return np.convolve(values, np.ones(window) / window, mode="valid")


def plot(run_root: Path, validation_root: Path) -> dict[str, Any]:
    train_episodes = _jsonl(run_root / "training_episodes.jsonl")
    updates = _jsonl(run_root / "updates.jsonl")
    val_episodes = _jsonl(validation_root / "validation_episodes.jsonl")
    if len(train_episodes) != 240 or len(updates) != 465 or len(val_episodes) != 60:
        raise ValueError("plotter requires the complete 240/465/60 result")
    figure_root = validation_root / "figures"
    figure_root.mkdir(exist_ok=False)

    train_return = np.asarray([row["episode_return_m2"] for row in train_episodes], dtype=float)
    train_coverage = np.asarray([row["final_coverage"] for row in train_episodes], dtype=float)
    loss = np.asarray([row["loss"] for row in updates], dtype=float)
    grad = np.asarray([row["grad_norm_pre_clip"] for row in updates], dtype=float)
    epsilon = np.asarray([row["epsilon"] for row in updates], dtype=float)

    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    axes[0, 0].plot(train_return, color="#93a4b8", alpha=0.45, label="episode")
    rolled = _rolling(train_return)
    axes[0, 0].plot(np.arange(rolled.size) + min(19, train_return.size - 1), rolled, color="#146c94", label="20-episode mean")
    axes[0, 0].set(title="Training discovered free area", xlabel="training scenario", ylabel="reward (m²)")
    axes[0, 0].legend()
    axes[0, 1].plot(train_coverage, color="#93a4b8", alpha=0.45)
    rolled = _rolling(train_coverage)
    axes[0, 1].plot(np.arange(rolled.size) + min(19, train_coverage.size - 1), rolled, color="#2a9d8f")
    axes[0, 1].set(title="Training final coverage", xlabel="training scenario", ylabel="reachable coverage")
    axes[1, 0].plot(loss, color="#e76f51", linewidth=0.8, label="TD loss")
    axes[1, 0].set_yscale("symlog")
    axes[1, 0].set(title="Optimizer loss", xlabel="Adam update", ylabel="loss (symlog)")
    right = axes[1, 0].twinx()
    right.plot(epsilon, color="#264653", alpha=0.7, label="epsilon")
    right.set_ylabel("epsilon")
    axes[1, 1].plot(grad, color="#f4a261", linewidth=0.8, label="pre-clip")
    axes[1, 1].axhline(10.0, color="#d62828", linestyle="--", label="clip=10")
    axes[1, 1].set_yscale("log")
    axes[1, 1].set(title="Gradient pressure", xlabel="Adam update", ylabel="global norm (log)")
    axes[1, 1].legend()
    fig.suptitle("Exact-matching joint-Q — full physical training")
    fig.savefig(figure_root / FIGURES[0], dpi=160)
    plt.close(fig)

    val_return = np.asarray([row["episode_return_m2"] for row in val_episodes], dtype=float)
    val_coverage = np.asarray([row["final_coverage"] for row in val_episodes], dtype=float)
    val_gain = np.asarray([row["coverage_gain"] for row in val_episodes], dtype=float)
    val_distance = np.asarray([sum(row["cumulative_distance_m"]) for row in val_episodes], dtype=float)
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), constrained_layout=True)
    axes[0, 0].plot(val_return, marker="o", markersize=3, linewidth=0.8, color="#146c94")
    axes[0, 0].axhline(val_return.mean(), color="#d62828", linestyle="--", label=f"mean={val_return.mean():.2f}")
    axes[0, 0].set(title="Held-out reward by scenario", xlabel="validation scenario", ylabel="reward (m²)")
    axes[0, 0].legend()
    axes[0, 1].hist(val_coverage, bins=12, color="#2a9d8f", edgecolor="white")
    axes[0, 1].set(title="Held-out final coverage", xlabel="reachable coverage", ylabel="count")
    axes[1, 0].scatter(val_distance, val_gain, c=val_return, cmap="viridis", s=28)
    axes[1, 0].set(title="Motion vs coverage gain", xlabel="team travel distance (m)", ylabel="coverage gain")
    axes[1, 1].boxplot([train_return, val_return], tick_labels=["train", "held-out"])
    axes[1, 1].set(title="Observed reward distributions", ylabel="episode reward (m²)")
    fig.suptitle("Exact-matching joint-Q — held-out physical validation")
    fig.savefig(figure_root / FIGURES[1], dpi=160)
    plt.close(fig)

    manifest = {
        "schema_version": "terra025-plot-manifest-v1",
        "figures": {
            name: {"sha256": _sha256(figure_root / name), "bytes": (figure_root / name).stat().st_size}
            for name in FIGURES
        },
    }
    with (validation_root / "plot_manifest.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(manifest, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", required=True)
    parser.add_argument("--validation-root", required=True)
    args = parser.parse_args()
    manifest = plot(Path(args.run_root).resolve(strict=True), Path(args.validation_root).resolve(strict=True))
    print(json.dumps(manifest, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
