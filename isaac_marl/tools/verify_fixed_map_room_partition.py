"""Independently verify a persisted TERRA-085 room-partition visualization."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True)
    parser.add_argument("--map-pgm", required=True)
    parser.add_argument("--map-yaml", required=True)
    parser.add_argument("--room-partition-json", required=True)
    parser.add_argument("--result-root", required=True)
    args = parser.parse_args(argv)
    repo = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repo / "isaac_marl").resolve(strict=True)))
    pgm = Path(args.map_pgm).resolve(strict=True)
    yaml = Path(args.map_yaml).resolve(strict=True)
    annotation = Path(args.room_partition_json).resolve(strict=True)
    result = Path(args.result_root).resolve(strict=True)
    summary = json.loads((result / "summary.json").read_text(encoding="utf-8"))
    png = result / "room_partition.png"
    errors: list[str] = []

    from isaac_marl.integrations.isaac3d_goal.occupancy_projection import (
        load_validated_reachable_component,
    )
    from isaac_marl.integrations.isaac3d_goal.room_coverage import (
        load_fixed_map_room_partition,
    )

    reachable = load_validated_reachable_component(
        pgm, yaml, occupancy_cell=0.1, seed_world_xy=(-6.4, 0.0),
        expected_shape=(180, 260), expected_denominator=22268,
    )
    partition = load_fixed_map_room_partition(
        annotation, reachable_mask=reachable, map_pgm=pgm, map_yaml=yaml,
    )
    if summary.get("schema_version") != "terra085-room-partition-visualization-v1":
        errors.append("summary schema mismatch")
    if summary.get("source_annotation_sha256") != _sha256(annotation):
        errors.append("annotation hash mismatch")
    if summary.get("partition") != partition.contract_payload():
        errors.append("partition contract mismatch")
    if summary.get("acceptance") != {
        "disjoint": True,
        "nonempty": True,
        "exact_reachable_cover": bool(np.array_equal(partition.labels >= 0, reachable)),
    }:
        errors.append("partition acceptance mismatch")
    artifact = summary.get("artifacts", {}).get("room_partition.png", {})
    if not png.is_file() or artifact != {
        "bytes": png.stat().st_size,
        "sha256": _sha256(png),
    }:
        errors.append("PNG artifact mismatch")
    else:
        signature = png.read_bytes()[:8]
        if signature != b"\x89PNG\r\n\x1a\n" or png.stat().st_size < 10000:
            errors.append("PNG is missing or implausibly small")
    verification = {
        "schema_version": "terra085-room-partition-verification-v1",
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "room_count": partition.room_count,
        "reachable_cells": partition.reachable_cells,
        "labels_sha256": partition.labels_sha256,
        "visualization_sha256": _sha256(png) if png.is_file() else None,
    }
    print(json.dumps(verification, sort_keys=True, allow_nan=False))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
