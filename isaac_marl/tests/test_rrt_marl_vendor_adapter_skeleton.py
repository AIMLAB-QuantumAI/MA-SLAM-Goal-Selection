"""Isolation and non-operational adapter tests for TASK-003."""

from __future__ import annotations

import ast
from dataclasses import MISSING, fields
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest


PACKAGE_ROOT = (
    Path(__file__).resolve().parents[1]
    / "isaac_marl"
    / "integrations"
    / "rrt_marl_vendor"
)
BOUNDARY_PATH = PACKAGE_ROOT / "boundary.py"
MODULE_NAME = "_task003_rrt_marl_vendor_boundary_skeleton"


def _load_boundary(module_name: str = MODULE_NAME):
    """Load only boundary.py because normal package import registers Gym tasks."""

    spec = importlib.util.spec_from_file_location(module_name, BOUNDARY_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not create boundary spec for {BOUNDARY_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(module_name, None)
        raise
    return module


B = _load_boundary()


class VendorAdapterSkeletonTests(unittest.TestCase):
    """Verify the skeleton stays isolated, explicit, and non-operational."""

    @classmethod
    def tearDownClass(cls) -> None:
        sys.modules.pop(MODULE_NAME, None)

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repository = Path(self.temp.name) / "repository"
        self.environment = self.repository / "environment"
        package = self.environment / "rrt_marl" / "marl_explore"
        package.mkdir(parents=True)
        for name in (
            "__init__.py",
            "config.py",
            "env.py",
            "frontier.py",
            "planner.py",
            "sensing.py",
        ):
            (package / name).write_text("# fake source\n", encoding="utf-8")
        self.outputs = B.MutableOutputRoots(
            cache=self.repository / ".cache/future",
            runs=self.repository / "runs/future",
            checkpoints=self.repository / "checkpoints/future",
            results=self.repository / "results/future",
            plots=self.repository / "plots/future",
            temporary=self.repository / "tmp/future",
        )
        self.config = B.VendorAdapterConfig(
            repository_root=self.repository,
            environment_root=self.environment,
            mutable_outputs=self.outputs,
        )

    def test_adapter_construction_stores_boundary_without_outputs(self) -> None:
        destinations = tuple(path for _, path in self.outputs.items())
        self.assertTrue(all(not Path(path).exists() for path in destinations))
        adapter = B.RRTMARLVendorAdapter(self.config)
        self.assertEqual(adapter.boundary.environment_root, self.environment.resolve())
        self.assertTrue(all(not Path(path).exists() for path in destinations))
        self.assertNotIn("marl_explore", sys.modules)

    def test_runtime_construction_fails_explicitly(self) -> None:
        adapter = B.RRTMARLVendorAdapter(self.config)
        with self.assertRaisesRegex(
            B.VendorRuntimeUnavailableError,
            "not implemented in TASK-003",
        ):
            adapter.construct_environment()

    def test_configuration_and_outputs_have_no_hidden_defaults(self) -> None:
        config_fields = {field.name: field for field in fields(B.VendorAdapterConfig)}
        for name in ("repository_root", "environment_root", "mutable_outputs"):
            self.assertIs(config_fields[name].default, MISSING)
            self.assertIs(config_fields[name].default_factory, MISSING)
        for field in fields(B.MutableOutputRoots):
            self.assertIs(field.default, MISSING)
            self.assertIs(field.default_factory, MISSING)

    def test_runtime_files_have_no_prohibited_imports(self) -> None:
        prohibited = {
            "marl_explore",
            "environment",
            "torch",
            "gymnasium",
            "skrl",
            "isaaclab",
            "isaacsim",
        }
        runtime_files = (
            PACKAGE_ROOT.parent / "__init__.py",
            PACKAGE_ROOT / "__init__.py",
            BOUNDARY_PATH,
        )
        found: list[str] = []
        for path in runtime_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = (alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    names = (node.module or "",)
                else:
                    continue
                for name in names:
                    if name.split(".", 1)[0].lower() in prohibited:
                        found.append(f"{path.name}:{node.lineno}:{name}")
        self.assertEqual(found, [])

    def test_boundary_has_no_write_or_process_calls(self) -> None:
        tree = ast.parse(
            BOUNDARY_PATH.read_text(encoding="utf-8"),
            filename=str(BOUNDARY_PATH),
        )
        prohibited_calls = {
            "mkdir",
            "makedirs",
            "touch",
            "torch.save",
            "numpy.save",
            "np.save",
            "subprocess.run",
            "subprocess.Popen",
            "os.system",
        }

        def call_name(node):
            parts = []
            while isinstance(node, ast.Attribute):
                parts.append(node.attr)
                node = node.value
            if isinstance(node, ast.Name):
                parts.append(node.id)
            return ".".join(reversed(parts))

        found: list[str] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = call_name(node.func)
            if name in prohibited_calls or name.rsplit(".", 1)[-1] in {
                "mkdir",
                "makedirs",
                "touch",
            }:
                found.append(f"{node.lineno}:{name}")
            if name == "open" or name.endswith(".open"):
                mode = None
                if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                    mode = node.args[1].value
                for keyword in node.keywords:
                    if keyword.arg == "mode" and isinstance(keyword.value, ast.Constant):
                        mode = keyword.value.value
                if isinstance(mode, str) and any(char in mode for char in "wax+"):
                    found.append(f"{node.lineno}:{name}[{mode}]")
        self.assertEqual(found, [])

    def test_loading_boundary_creates_nothing_in_fake_trees(self) -> None:
        before = sorted(
            path.relative_to(self.repository).as_posix()
            for path in self.repository.rglob("*")
        )
        isolated_name = "_task003_rrt_marl_vendor_boundary_load_check"
        try:
            _load_boundary(isolated_name)
        finally:
            sys.modules.pop(isolated_name, None)
        after = sorted(
            path.relative_to(self.repository).as_posix()
            for path in self.repository.rglob("*")
        )
        self.assertEqual(after, before)
        self.assertNotIn("marl_explore", sys.modules)


if __name__ == "__main__":
    unittest.main()
