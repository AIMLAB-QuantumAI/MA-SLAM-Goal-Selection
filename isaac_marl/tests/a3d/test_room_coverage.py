from __future__ import annotations

import hashlib
from pathlib import Path
import unittest

import numpy as np

from isaac_marl.integrations.isaac3d_goal.occupancy_projection import (
    FREE,
    UNKNOWN,
    load_validated_reachable_component,
)
from isaac_marl.integrations.isaac3d_goal.room_coverage import (
    load_fixed_map_room_partition,
)


REPO = Path(__file__).resolve().parents[3]
PGM = REPO / "environment/rrt_marl/map_pohang_open.pgm"
YAML = REPO / "environment/rrt_marl/map_pohang_open.yaml"
ANNOTATION = (
    REPO / "isaac_marl/configs/active_exploration/fixed_map_room_partition_v1.json"
)


class FixedMapRoomCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reachable = load_validated_reachable_component(
            PGM,
            YAML,
            occupancy_cell=0.1,
            seed_world_xy=(-6.4, 0.0),
            expected_shape=(180, 260),
            expected_denominator=22268,
        )
        cls.partition = load_fixed_map_room_partition(
            ANNOTATION,
            reachable_mask=cls.reachable,
            map_pgm=PGM,
            map_yaml=YAML,
        )

    def test_partition_is_exact_disjoint_nonempty_and_byte_frozen(self) -> None:
        partition = self.partition
        self.assertEqual(partition.room_count, 8)
        self.assertEqual(partition.reachable_cells, 22268)
        self.assertEqual(sum(partition.cell_counts), int(self.reachable.sum()))
        self.assertTrue(all(value > 0 for value in partition.cell_counts))
        self.assertTrue(np.array_equal(partition.labels >= 0, self.reachable))
        self.assertEqual(
            hashlib.sha256(
                np.ascontiguousarray(partition.labels, dtype=np.int16).tobytes()
            ).hexdigest(),
            "641fe1293c60632912bb77e3e9731db6a17f945f8a3d35ea507f07433584cf13",
        )

    def test_small_uncovered_room_is_not_hidden_by_global_coverage(self) -> None:
        belief = np.full(self.reachable.shape, UNKNOWN, dtype=np.int8)
        belief[self.reachable] = FREE
        smallest = int(np.argmin(self.partition.cell_counts))
        cells = np.argwhere(self.partition.labels == smallest)
        missing = int(np.ceil(0.02 * len(cells)))
        belief[tuple(cells[:missing].T)] = UNKNOWN
        global_coverage = float(np.count_nonzero((belief == FREE) & self.reachable) / 22268)
        stats = self.partition.stats(belief, threshold=0.99)
        self.assertGreater(global_coverage, 0.99)
        self.assertLess(stats.coverage[smallest], 0.99)
        self.assertFalse(stats.all_rooms_at_threshold)
        self.assertEqual(stats.rooms_at_threshold, 7)

    def test_balanced_score_equalizes_fractional_room_progress_and_preserves_scale(self) -> None:
        full = np.full(self.reachable.shape, UNKNOWN, dtype=np.int8)
        full[self.reachable] = FREE
        full_stats = self.partition.stats(full, threshold=0.99)
        self.assertAlmostEqual(full_stats.balanced_score_m2, 222.68, places=12)
        self.assertEqual(full_stats.minimum_coverage, 1.0)
        self.assertTrue(full_stats.all_rooms_at_threshold)
        losses = []
        for index in range(self.partition.room_count):
            belief = full.copy()
            room_cells = np.argwhere(self.partition.labels == index)
            removed = max(1, int(round(0.1 * len(room_cells))))
            belief[tuple(room_cells[:removed].T)] = UNKNOWN
            score = self.partition.stats(belief, threshold=0.99).balanced_score_m2
            loss = full_stats.balanced_score_m2 - score
            expected = 222.68 / 8.0 * removed / len(room_cells)
            self.assertAlmostEqual(loss, expected, places=12)
            losses.append(loss)
        self.assertLess(max(losses) - min(losses), 0.02)


if __name__ == "__main__":
    unittest.main()
