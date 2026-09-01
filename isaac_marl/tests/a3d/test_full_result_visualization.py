from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np


ISAAC_MARL_ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ISAAC_MARL_ROOT / "tools" / "visualize_isaac3d_joint_q_full_result.py"
SPEC = importlib.util.spec_from_file_location("full_result_visualization", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class FullResultVisualizationTests(unittest.TestCase):
    def test_rolling_is_prefix_safe_and_length_preserving(self) -> None:
        result = MODULE._rolling(np.asarray([1.0, 3.0, 5.0, 7.0]), 3)
        np.testing.assert_allclose(result, [1.0, 2.0, 3.0, 5.0])

    def test_stats_are_population_statistics(self) -> None:
        result = MODULE._stats([1.0, 2.0, 3.0])
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["mean"], 2.0)
        self.assertAlmostEqual(result["std"], np.std([1.0, 2.0, 3.0]))
        self.assertEqual(result["median"], 2.0)

    def test_output_must_be_new_and_under_results(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "environment").mkdir()
            (root / "results" / "active_exploration").mkdir(parents=True)
            run = root / "run"
            validation = root / "validation"
            run.mkdir()
            validation.mkdir()
            accepted = MODULE._safe_output_root(
                root,
                run,
                validation,
                root / "results" / "active_exploration" / "fresh",
            )
            self.assertEqual(accepted.name, "fresh")
            with self.assertRaises(ValueError):
                MODULE._safe_output_root(root, run, validation, root / "outside")
            with self.assertRaises(ValueError):
                MODULE._safe_output_root(root, run, validation, root / "environment" / "bad")


if __name__ == "__main__":
    unittest.main()
