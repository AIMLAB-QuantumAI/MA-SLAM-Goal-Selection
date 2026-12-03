"""Path-only tests for the TASK-003 external boundary."""

from __future__ import annotations

from dataclasses import replace
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest


BOUNDARY_PATH = (
    Path(__file__).resolve().parents[1]
    / "isaac_marl"
    / "integrations"
    / "rrt_marl_vendor"
    / "boundary.py"
)
MODULE_NAME = "_task003_rrt_marl_vendor_boundary_paths"


def _load_boundary():
    """Load only boundary.py, avoiding parent-package registration effects."""

    spec = importlib.util.spec_from_file_location(MODULE_NAME, BOUNDARY_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not create boundary spec for {BOUNDARY_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(MODULE_NAME, None)
        raise
    return module


B = _load_boundary()


class VendorPathTests(unittest.TestCase):
    """Exercise normalization, layout validation, and mutable-path rejection."""

    @classmethod
    def tearDownClass(cls) -> None:
        sys.modules.pop(MODULE_NAME, None)

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repository = Path(self.temp.name) / "repository"
        self.environment = self.repository / "environment"
        self.package = self.environment / "rrt_marl" / "marl_explore"
        self.package.mkdir(parents=True)
        for name in (
            "__init__.py",
            "config.py",
            "env.py",
            "frontier.py",
            "planner.py",
            "sensing.py",
        ):
            (self.package / name).write_text("# fake source\n", encoding="utf-8")
        self.map_path = self.environment / "rrt_marl" / "fake_map.pgm"
        self.map_path.write_text("P2\n1 1\n255\n0\n", encoding="utf-8")
        self.outputs = B.MutableOutputRoots(
            cache=Path(".cache/active_exploration"),
            runs=Path("runs/active_exploration"),
            checkpoints=Path("checkpoints/active_exploration"),
            results=Path("results/active_exploration"),
            plots=Path("plots/active_exploration"),
            temporary=Path("tmp/active_exploration"),
        )

    def config(self, **changes):
        values = {
            "repository_root": self.repository,
            "environment_root": Path("environment"),
            "mutable_outputs": self.outputs,
            "map_inputs": (Path("environment/rrt_marl/fake_map.pgm"),),
        }
        values.update(changes)
        return B.VendorAdapterConfig(**values)

    def test_valid_layout_resolves_absolute_paths_against_repository(self) -> None:
        other_cwd = Path(self.temp.name) / "other_cwd"
        other_cwd.mkdir()
        original_cwd = Path.cwd()
        try:
            os.chdir(other_cwd)
            boundary = self.config().resolve_and_validate()
        finally:
            os.chdir(original_cwd)

        paths = (
            boundary.repository_root,
            boundary.environment_root,
            boundary.rrt_marl_root,
            boundary.marl_explore_root,
            *boundary.map_inputs,
            *(path for _, path in boundary.mutable_outputs.items()),
        )
        self.assertTrue(all(Path(path).is_absolute() for path in paths))
        self.assertEqual(boundary.environment_root, self.environment.resolve())
        self.assertEqual(boundary.map_inputs, (self.map_path.resolve(),))
        self.assertEqual(
            boundary.mutable_outputs.cache,
            (self.repository / ".cache/active_exploration").resolve(),
        )

    def test_missing_required_source_file_raises_layout_error(self) -> None:
        (self.package / "planner.py").unlink()
        with self.assertRaisesRegex(B.VendorLayoutError, "planner.py"):
            self.config().resolve_and_validate()

    def test_missing_repository_root_raises_layout_error(self) -> None:
        missing = Path(self.temp.name) / "missing_repository"
        with self.assertRaises(B.VendorLayoutError):
            self.config(repository_root=missing).resolve_and_validate()

    def test_relative_repository_root_is_not_inferred_from_cwd(self) -> None:
        with self.assertRaisesRegex(B.VendorLayoutError, "absolute path"):
            self.config(repository_root=Path("repository")).resolve_and_validate()

    def test_missing_environment_root_raises_layout_error(self) -> None:
        with self.assertRaises(B.VendorLayoutError):
            self.config(environment_root="absent_environment").resolve_and_validate()

    def test_valid_map_inside_environment_is_accepted(self) -> None:
        boundary = self.config(map_inputs=(self.map_path,)).resolve_and_validate()
        self.assertEqual(boundary.map_inputs, (self.map_path.resolve(),))

    def test_missing_map_raises_layout_error(self) -> None:
        with self.assertRaises(B.VendorLayoutError):
            self.config(map_inputs=("environment/missing.pgm",)).resolve_and_validate()

    def test_map_directory_raises_layout_error(self) -> None:
        with self.assertRaises(B.VendorLayoutError):
            self.config(map_inputs=(self.package,)).resolve_and_validate()

    def test_map_outside_environment_is_rejected(self) -> None:
        outside = self.repository / "outside_map.pgm"
        outside.write_text("P2\n1 1\n255\n0\n", encoding="utf-8")
        with self.assertRaisesRegex(B.VendorLayoutError, "beneath"):
            self.config(map_inputs=(outside,)).resolve_and_validate()

    def test_output_equal_to_environment_is_rejected(self) -> None:
        outputs = replace(self.outputs, cache=self.environment)
        with self.assertRaisesRegex(B.UnsafeMutablePathError, "cache"):
            self.config(mutable_outputs=outputs).resolve_and_validate()

    def test_direct_and_deep_descendants_are_rejected(self) -> None:
        for unsafe in (
            self.environment / "output",
            self.environment / "deep" / "nested" / "output",
        ):
            with self.subTest(unsafe=unsafe):
                outputs = replace(self.outputs, results=unsafe)
                with self.assertRaisesRegex(B.UnsafeMutablePathError, "results"):
                    self.config(mutable_outputs=outputs).resolve_and_validate()

    def test_dot_dot_path_resolving_into_environment_is_rejected(self) -> None:
        unsafe = self.repository / "safe" / ".." / "environment" / "output"
        outputs = replace(self.outputs, plots=unsafe)
        with self.assertRaisesRegex(B.UnsafeMutablePathError, "plots"):
            self.config(mutable_outputs=outputs).resolve_and_validate()

    def test_nonexistent_descendant_is_rejected(self) -> None:
        unsafe = self.environment / "does_not_exist" / "output"
        self.assertFalse(unsafe.exists())
        outputs = replace(self.outputs, temporary=unsafe)
        with self.assertRaisesRegex(B.UnsafeMutablePathError, "temporary"):
            self.config(mutable_outputs=outputs).resolve_and_validate()
        self.assertFalse(unsafe.exists())

    def test_sibling_outputs_are_accepted_without_creation(self) -> None:
        expected = [self.repository / path for _, path in self.outputs.items()]
        self.assertTrue(all(not path.exists() for path in expected))
        boundary = self.config().resolve_and_validate()
        self.assertTrue(all(not path.exists() for path in expected))
        self.assertEqual(
            tuple(name for name, _ in boundary.mutable_outputs.items()),
            ("cache", "runs", "checkpoints", "results", "plots", "temporary"),
        )

    def test_all_six_mutable_roots_are_validated_independently(self) -> None:
        for semantic_name, _ in self.outputs.items():
            with self.subTest(semantic_name=semantic_name):
                outputs = replace(
                    self.outputs,
                    **{semantic_name: self.environment / semantic_name},
                )
                with self.assertRaisesRegex(B.UnsafeMutablePathError, semantic_name):
                    self.config(mutable_outputs=outputs).resolve_and_validate()

    def test_symlink_into_environment_is_rejected_when_supported(self) -> None:
        link = self.repository / "vendor_link"
        try:
            link.symlink_to(self.environment, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"directory symlink unavailable: {exc}")
        outputs = replace(self.outputs, checkpoints=link / "future")
        with self.assertRaisesRegex(B.UnsafeMutablePathError, "checkpoints"):
            self.config(mutable_outputs=outputs).resolve_and_validate()


if __name__ == "__main__":
    unittest.main()
