"""Render the project-owned TERRA-085 fixed-map room coverage annotation."""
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
    parser.add_argument("--output-root", required=True)
    args = parser.parse_args(argv)
    repo = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repo / "isaac_marl").resolve(strict=True)))
    pgm = Path(args.map_pgm).resolve(strict=True)
    yaml = Path(args.map_yaml).resolve(strict=True)
    annotation = Path(args.room_partition_json).resolve(strict=True)
    output = Path(args.output_root).resolve(strict=False)
    environment = (repo / "environment").resolve(strict=True)
    if output == environment or environment in output.parents:
        raise RuntimeError("output root must stay outside environment/**")
    output.mkdir(parents=True, exist_ok=False)

    from isaac_marl.integrations.isaac3d_goal.occupancy_projection import (
        load_validated_reachable_component,
    )
    from isaac_marl.integrations.isaac3d_goal.room_coverage import (
        load_fixed_map_room_partition,
    )

    reachable = load_validated_reachable_component(
        pgm,
        yaml,
        occupancy_cell=0.1,
        seed_world_xy=(-6.4, 0.0),
        expected_shape=(180, 260),
        expected_denominator=22268,
    )
    partition = load_fixed_map_room_partition(
        annotation,
        reachable_mask=reachable,
        map_pgm=pgm,
        map_yaml=yaml,
    )

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    colors = [
        "#4477AA", "#66CCEE", "#228833", "#CCBB44",
        "#EE6677", "#AA3377", "#BBBBBB", "#EE7733",
    ]
    rendered = np.ma.masked_where(partition.labels < 0, partition.labels)
    figure, axis = plt.subplots(figsize=(16, 10), constrained_layout=True)
    axis.imshow(
        rendered,
        origin="lower",
        interpolation="nearest",
        cmap=ListedColormap(colors),
        vmin=-0.5,
        vmax=partition.room_count - 0.5,
        extent=(-13.0, 13.0, -10.0, 8.0),
    )
    for index, (xy, name) in enumerate(zip(partition.seed_world_xy, partition.room_names)):
        axis.scatter([xy[0]], [xy[1]], marker="*", s=150, c="black", edgecolors="white")
        axis.annotate(
            str(index + 1), xy=xy, xytext=(5, 5), textcoords="offset points",
            color="black", weight="bold",
        )
    axis.set_title(
        "TERRA-085 all-room coverage partition\n"
        "Six room regions + north/south circulation; every region must reach 99%"
    )
    axis.set_xlabel("world x [m]")
    axis.set_ylabel("world y [m]")
    axis.set_xlim(-13.0, 13.0)
    axis.set_ylim(-10.0, 8.0)
    axis.grid(alpha=0.18)
    handles = [
        Patch(
            facecolor=colors[index],
            label=(
                f"{index + 1}. {name}: {partition.cell_counts[index]} cells "
                f"({partition.cell_counts[index] * 0.01:.2f} m²)"
            ),
        )
        for index, name in enumerate(partition.room_names)
    ]
    axis.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.29), ncol=2)
    png = output / "room_partition.png"
    figure.savefig(png, dpi=150)
    plt.close(figure)

    summary = {
        "schema_version": "terra085-room-partition-visualization-v1",
        "status": "PASS",
        "source_annotation": annotation.as_posix(),
        "source_annotation_sha256": _sha256(annotation),
        "map_pgm_sha256": _sha256(pgm),
        "map_yaml_sha256": _sha256(yaml),
        "partition": partition.contract_payload(),
        "acceptance": {
            "disjoint": True,
            "nonempty": all(value > 0 for value in partition.cell_counts),
            "exact_reachable_cover": bool(np.array_equal(partition.labels >= 0, reachable)),
        },
        "artifacts": {
            "room_partition.png": {
                "bytes": png.stat().st_size,
                "sha256": _sha256(png),
            }
        },
    }
    summary_path = output / "summary.json"
    summary_path.write_text(
        json.dumps(summary, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"status": "PASS", "output_root": output.as_posix()}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
