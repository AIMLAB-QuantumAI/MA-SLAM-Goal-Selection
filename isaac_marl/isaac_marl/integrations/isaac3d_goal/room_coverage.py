"""Versioned room-wise coverage for the fixed Pohang active-exploration map."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from .errors import Isaac3DContractError
from .occupancy_projection import FREE


ROOM_PARTITION_SCHEMA = "terra085-fixed-map-room-partition-v1"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _array_sha256(array: np.ndarray, *, dtype: np.dtype[Any]) -> str:
    payload = np.ascontiguousarray(array, dtype=dtype)
    return hashlib.sha256(payload.tobytes()).hexdigest()


@dataclass(frozen=True)
class RoomCoverageStats:
    """Known-free coverage for every declared room/coverage region."""

    room_ids: tuple[str, ...]
    room_names: tuple[str, ...]
    known_free_cells: tuple[int, ...]
    total_cells: tuple[int, ...]
    coverage: tuple[float, ...]
    minimum_coverage: float
    rooms_at_threshold: int
    all_rooms_at_threshold: bool
    threshold: float
    balanced_score_m2: float


@dataclass(frozen=True)
class FixedMapRoomPartition:
    """Disjoint 8-neighbour geodesic Voronoi regions over one reachable mask."""

    schema_version: str
    annotation_id: str
    annotation_note: str
    room_ids: tuple[str, ...]
    room_names: tuple[str, ...]
    seed_world_xy: tuple[tuple[float, float], ...]
    seed_cells: tuple[tuple[int, int], ...]
    cell_counts: tuple[int, ...]
    labels: np.ndarray
    reachable_mask_sha256: str
    labels_sha256: str
    cell_m: float
    origin_xy: tuple[float, float]

    @property
    def room_count(self) -> int:
        return len(self.room_ids)

    @property
    def reachable_cells(self) -> int:
        return int(sum(self.cell_counts))

    @property
    def reachable_area_m2(self) -> float:
        return float(self.reachable_cells * self.cell_m * self.cell_m)

    def stats(
        self,
        belief: np.ndarray,
        *,
        threshold: float,
    ) -> RoomCoverageStats:
        if tuple(belief.shape) != tuple(self.labels.shape):
            raise Isaac3DContractError("room coverage belief shape does not match partition")
        if not math.isfinite(threshold) or not 0.0 < threshold <= 1.0:
            raise Isaac3DContractError("room coverage threshold must be in (0,1]")
        known_free = np.asarray(belief) == FREE
        known_counts = tuple(
            int(np.count_nonzero(known_free & (self.labels == index)))
            for index in range(self.room_count)
        )
        coverages = tuple(
            float(known / total) for known, total in zip(known_counts, self.cell_counts)
        )
        rooms_at_threshold = sum(value >= threshold for value in coverages)
        mean_coverage = float(sum(coverages) / self.room_count)
        return RoomCoverageStats(
            room_ids=self.room_ids,
            room_names=self.room_names,
            known_free_cells=known_counts,
            total_cells=self.cell_counts,
            coverage=coverages,
            minimum_coverage=float(min(coverages)),
            rooms_at_threshold=int(rooms_at_threshold),
            all_rooms_at_threshold=rooms_at_threshold == self.room_count,
            threshold=float(threshold),
            balanced_score_m2=float(mean_coverage * self.reachable_area_m2),
        )

    def contract_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "annotation_id": self.annotation_id,
            "annotation_note": self.annotation_note,
            "partition_method": "eight_neighbor_geodesic_voronoi_seed_order_tiebreak",
            "room_ids": list(self.room_ids),
            "room_names": list(self.room_names),
            "seed_world_xy": [list(value) for value in self.seed_world_xy],
            "seed_cells": [list(value) for value in self.seed_cells],
            "cell_counts": list(self.cell_counts),
            "room_count": self.room_count,
            "reachable_cells": self.reachable_cells,
            "reachable_area_m2": self.reachable_area_m2,
            "reachable_mask_sha256": self.reachable_mask_sha256,
            "labels_sha256": self.labels_sha256,
            "cell_m": self.cell_m,
            "origin_xy": list(self.origin_xy),
        }


def _strict_object(payload: Any, *, required: set[str], label: str) -> dict[str, Any]:
    if not isinstance(payload, dict) or set(payload) != required:
        raise Isaac3DContractError(f"{label} fields must be exactly {sorted(required)}")
    return payload


def load_fixed_map_room_partition(
    annotation_path: str | Path,
    *,
    reachable_mask: np.ndarray,
    map_pgm: str | Path,
    map_yaml: str | Path,
) -> FixedMapRoomPartition:
    """Load, construct and byte-validate the project-owned fixed-map annotation."""

    annotation = Path(annotation_path).resolve(strict=True)
    pgm = Path(map_pgm).resolve(strict=True)
    yaml = Path(map_yaml).resolve(strict=True)
    with annotation.open("r", encoding="utf-8") as stream:
        payload = _strict_object(
            json.load(stream),
            required={
                "schema_version", "annotation_id", "annotation_note", "map_identity",
                "grid", "partition_method", "rooms", "labels_sha256",
            },
            label="room partition",
        )
    if payload["schema_version"] != ROOM_PARTITION_SCHEMA:
        raise Isaac3DContractError("room partition schema mismatch")
    if payload["partition_method"] != "eight_neighbor_geodesic_voronoi_seed_order_tiebreak":
        raise Isaac3DContractError("room partition method mismatch")
    map_identity = _strict_object(
        payload["map_identity"],
        required={"pgm_sha256", "yaml_sha256"},
        label="room partition map identity",
    )
    if _sha256(pgm) != map_identity["pgm_sha256"] or _sha256(yaml) != map_identity["yaml_sha256"]:
        raise Isaac3DContractError("room partition vendor map identity mismatch")
    grid = _strict_object(
        payload["grid"],
        required={
            "shape", "cell_m", "origin_xy", "reachable_cells", "reachable_mask_sha256",
        },
        label="room partition grid",
    )
    mask = np.ascontiguousarray(reachable_mask, dtype=np.bool_)
    shape = tuple(int(value) for value in grid["shape"])
    cell_m = float(grid["cell_m"])
    origin_xy = tuple(float(value) for value in grid["origin_xy"])
    if mask.ndim != 2 or tuple(mask.shape) != shape:
        raise Isaac3DContractError("room partition reachable-mask shape mismatch")
    if not math.isfinite(cell_m) or cell_m <= 0.0 or len(origin_xy) != 2:
        raise Isaac3DContractError("room partition grid geometry is invalid")
    reachable_cells = int(mask.sum())
    reachable_hash = _array_sha256(mask, dtype=np.uint8)
    if reachable_cells != int(grid["reachable_cells"]):
        raise Isaac3DContractError("room partition reachable-cell count mismatch")
    if reachable_hash != grid["reachable_mask_sha256"]:
        raise Isaac3DContractError("room partition reachable-mask identity mismatch")

    rooms = payload["rooms"]
    if not isinstance(rooms, list) or len(rooms) < 2:
        raise Isaac3DContractError("room partition requires at least two rooms")
    room_ids: list[str] = []
    room_names: list[str] = []
    seed_world_xy: list[tuple[float, float]] = []
    seed_cells: list[tuple[int, int]] = []
    expected_counts: list[int] = []
    labels = np.full(shape, -1, dtype=np.int16)
    queue: deque[tuple[int, int]] = deque()
    for index, item in enumerate(rooms):
        room = _strict_object(
            item,
            required={"id", "name", "seed_world_xy", "expected_cells"},
            label=f"room {index}",
        )
        room_id = str(room["id"])
        name = str(room["name"])
        xy = tuple(float(value) for value in room["seed_world_xy"])
        if not room_id or not name or len(xy) != 2 or room_id in room_ids:
            raise Isaac3DContractError(f"room {index} identity/seed is invalid")
        col = math.floor((xy[0] - origin_xy[0]) / cell_m)
        row = math.floor((xy[1] - origin_xy[1]) / cell_m)
        cell = (row, col)
        if not (0 <= row < shape[0] and 0 <= col < shape[1] and mask[cell]):
            raise Isaac3DContractError(f"room {room_id} seed is not reachable free")
        if labels[cell] >= 0:
            raise Isaac3DContractError("room seeds must occupy distinct cells")
        room_ids.append(room_id)
        room_names.append(name)
        seed_world_xy.append(xy)
        seed_cells.append(cell)
        expected_counts.append(int(room["expected_cells"]))
        labels[cell] = index
        queue.append(cell)

    while queue:
        row, col = queue.popleft()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = row + dr, col + dc
                if (
                    0 <= nr < shape[0]
                    and 0 <= nc < shape[1]
                    and mask[nr, nc]
                    and labels[nr, nc] < 0
                ):
                    labels[nr, nc] = labels[row, col]
                    queue.append((nr, nc))
    if np.any(mask & (labels < 0)) or np.any(~mask & (labels >= 0)):
        raise Isaac3DContractError("room masks do not exactly partition reachable free cells")
    cell_counts = tuple(int(np.count_nonzero(labels == index)) for index in range(len(rooms)))
    if any(value <= 0 for value in cell_counts) or cell_counts != tuple(expected_counts):
        raise Isaac3DContractError("room partition cell counts do not match annotation")
    labels_hash = _array_sha256(labels, dtype=np.int16)
    if labels_hash != payload["labels_sha256"]:
        raise Isaac3DContractError("room partition label identity mismatch")
    return FixedMapRoomPartition(
        schema_version=ROOM_PARTITION_SCHEMA,
        annotation_id=str(payload["annotation_id"]),
        annotation_note=str(payload["annotation_note"]),
        room_ids=tuple(room_ids),
        room_names=tuple(room_names),
        seed_world_xy=tuple(seed_world_xy),
        seed_cells=tuple(seed_cells),
        cell_counts=cell_counts,
        labels=np.ascontiguousarray(labels),
        reachable_mask_sha256=reachable_hash,
        labels_sha256=labels_hash,
        cell_m=cell_m,
        origin_xy=origin_xy,
    )


__all__ = [
    "FixedMapRoomPartition",
    "ROOM_PARTITION_SCHEMA",
    "RoomCoverageStats",
    "load_fixed_map_room_partition",
]
