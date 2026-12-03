"""Frozen full-run protocol for the existing exact-matching joint-Q baselines.

This module contains no simulator and no learning algorithm. It validates the project-owned
240/60 scenario registry and makes the counts used by the full Isaac runner independently testable.
``training_epochs`` repeats only the fixed training registry; held-out validation remains one pass.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any


class FullTrainingProtocolError(ValueError):
    """Raised when frozen full-run inputs do not satisfy the approved protocol."""


@dataclass(frozen=True)
class PhysicalScenario:
    scenario_id: str
    split: str
    scenario_sha256: str
    spawns_xy: tuple[tuple[float, float], ...]
    headings_rad: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True)
class FullTrainingProtocol:
    train_scenarios: int = 240
    training_epochs: int = 1
    validation_scenarios: int = 60
    decisions_per_scenario: int = 2
    warmup_transitions: int = 16
    replay_capacity: int = 512
    batch_size: int = 16
    hard_sync_interval_updates: int = 32
    epsilon_start: float = 1.0
    epsilon_end: float = 0.1
    epsilon_decay_transitions: int = 400

    @property
    def training_episodes(self) -> int:
        return self.train_scenarios * self.training_epochs

    @property
    def training_transitions(self) -> int:
        return self.training_episodes * self.decisions_per_scenario

    @property
    def optimizer_updates(self) -> int:
        return max(self.training_transitions - self.warmup_transitions + 1, 0)

    @property
    def validation_decisions(self) -> int:
        return self.validation_scenarios * self.decisions_per_scenario

    @property
    def explicit_resets(self) -> int:
        return self.training_episodes + self.validation_scenarios - 1

    @property
    def target_syncs(self) -> int:
        return self.optimizer_updates // self.hard_sync_interval_updates

    def validate(self) -> None:
        positive = (
            self.train_scenarios, self.training_epochs, self.validation_scenarios,
            self.decisions_per_scenario, self.warmup_transitions,
            self.replay_capacity, self.batch_size,
            self.hard_sync_interval_updates, self.epsilon_decay_transitions,
        )
        if any(isinstance(value, bool) or int(value) < 1 for value in positive):
            raise FullTrainingProtocolError("all count fields must be positive integers")
        if self.replay_capacity < self.training_transitions:
            raise FullTrainingProtocolError("replay capacity must retain the complete training set")
        if self.batch_size > self.warmup_transitions:
            raise FullTrainingProtocolError("batch size cannot exceed warmup transitions")
        if not (0.0 <= self.epsilon_end <= self.epsilon_start <= 1.0):
            raise FullTrainingProtocolError("epsilon schedule must satisfy 0 <= end <= start <= 1")


def _scenario(item: Any, *, expected_split: str, prefix: str) -> PhysicalScenario:
    if not isinstance(item, dict):
        raise FullTrainingProtocolError("scenario entries must be JSON objects")
    scenario_id = item.get("scenario_id")
    if not isinstance(scenario_id, str) or not scenario_id.startswith(prefix):
        raise FullTrainingProtocolError(f"scenario_id must start with {prefix}")
    split = item.get("split")
    if split != expected_split:
        raise FullTrainingProtocolError(
            f"{scenario_id} split {split!r} != {expected_split!r}"
        )
    digest = item.get("scenario_sha256")
    if not isinstance(digest, str) or len(digest) != 64:
        raise FullTrainingProtocolError(f"{scenario_id} has invalid scenario_sha256")
    raw_spawns = item.get("spawns")
    if not isinstance(raw_spawns, list) or len(raw_spawns) != 4:
        raise FullTrainingProtocolError(f"{scenario_id} must contain four spawns")
    spawns: list[tuple[float, float]] = []
    for raw_xy in raw_spawns:
        if not isinstance(raw_xy, list) or len(raw_xy) != 2:
            raise FullTrainingProtocolError(f"{scenario_id} spawn must be XY")
        xy = (float(raw_xy[0]), float(raw_xy[1]))
        if not all(math.isfinite(value) for value in xy):
            raise FullTrainingProtocolError(f"{scenario_id} spawn contains NaN/Inf")
        spawns.append(xy)
    if item.get("static_validation_passed") is not True:
        raise FullTrainingProtocolError(f"{scenario_id} is not statically qualified")
    return PhysicalScenario(
        scenario_id=scenario_id,
        split=split,
        scenario_sha256=digest,
        spawns_xy=tuple(spawns),
    )


def load_frozen_train_validation_split(
    path: str | Path,
    *,
    protocol: FullTrainingProtocol | None = None,
) -> tuple[tuple[PhysicalScenario, ...], tuple[PhysicalScenario, ...], dict[str, Any]]:
    """Load and strictly validate the canonical V2 train/validation scenario split."""

    selected = protocol or FullTrainingProtocol()
    selected.validate()
    split_path = Path(path).resolve(strict=True)
    try:
        payload = json.loads(split_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FullTrainingProtocolError(f"cannot load split JSON: {exc}") from exc
    if payload.get("schema_version") != "fixed-map-train-val-spawn-split-v2":
        raise FullTrainingProtocolError("split schema is not fixed-map-train-val-spawn-split-v2")
    if payload.get("split_id") != "POHANG-SPAWN-TRAIN-VAL-V2":
        raise FullTrainingProtocolError("split_id is not POHANG-SPAWN-TRAIN-VAL-V2")
    if payload.get("heading_policy") != "all_zero":
        raise FullTrainingProtocolError("the physical full-run requires all-zero headings")
    training = tuple(
        _scenario(item, expected_split="training", prefix="TR")
        for item in payload.get("training_scenarios", [])
    )
    validation = tuple(
        _scenario(item, expected_split="model_selection_validation", prefix="VA")
        for item in payload.get("validation_scenarios", [])
    )
    if len(training) != selected.train_scenarios:
        raise FullTrainingProtocolError(
            f"training scenario count {len(training)} != {selected.train_scenarios}"
        )
    if len(validation) != selected.validation_scenarios:
        raise FullTrainingProtocolError(
            f"validation scenario count {len(validation)} != {selected.validation_scenarios}"
        )
    ids = [item.scenario_id for item in (*training, *validation)]
    hashes = [item.scenario_sha256 for item in (*training, *validation)]
    if len(set(ids)) != len(ids) or len(set(hashes)) != len(hashes):
        raise FullTrainingProtocolError("scenario IDs and fingerprints must be globally unique")
    metadata = {
        "schema_version": payload["schema_version"],
        "split_id": payload["split_id"],
        "component_mask_sha256": payload.get("component_mask_sha256"),
        "training_scenario_ids": [item.scenario_id for item in training],
        "validation_scenario_ids": [item.scenario_id for item in validation],
    }
    return training, validation, metadata


__all__ = [
    "FullTrainingProtocol",
    "FullTrainingProtocolError",
    "PhysicalScenario",
    "load_frozen_train_validation_split",
]
