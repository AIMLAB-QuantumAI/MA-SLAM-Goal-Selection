"""Synthetic tests for controlled reset-only vendor runtime integration."""

import ast
from dataclasses import fields, replace
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest

import torch


ADAPTER_DIR = (
    Path(__file__).resolve().parents[1]
    / "isaac_marl"
    / "integrations"
    / "rrt_marl_vendor"
)
TEST_PACKAGE = "task007_project_vendor_adapter"
package = ModuleType(TEST_PACKAGE)
package.__path__ = [str(ADAPTER_DIR)]
package.__package__ = TEST_PACKAGE
sys.modules[TEST_PACKAGE] = package


def load_project_module(short_name: str) -> ModuleType:
    name = f"{TEST_PACKAGE}.{short_name}"
    spec = importlib.util.spec_from_file_location(name, ADAPTER_DIR / f"{short_name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


boundary_module = load_project_module("boundary")
snapshot_module = load_project_module("observation_snapshot")
runtime_module = load_project_module("runtime_reset")

MutableOutputRoots = boundary_module.MutableOutputRoots
VendorAdapterConfig = boundary_module.VendorAdapterConfig
VendorResetConfig = runtime_module.VendorResetConfig
VendorResetSnapshotResult = runtime_module.VendorResetSnapshotResult
VendorRuntimeError = runtime_module.VendorRuntimeError
VendorRuntimeConfigError = runtime_module.VendorRuntimeConfigError
VendorImportConflictError = runtime_module.VendorImportConflictError
VendorModuleOriginError = runtime_module.VendorModuleOriginError
VendorResetConstructionError = runtime_module.VendorResetConstructionError
capture_snapshot = runtime_module.capture_vendor_reset_snapshot


CONFIG_SOURCE = """\
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
CACHE_DIR = str(BASE / 'vendor-default-cache')
RUNS_DIR = str(BASE / 'vendor-default-runs')
EVAL_MAP_PGM = str(BASE / 'default.pgm')
EVAL_MAP_YAML = str(BASE / 'default.yaml')
SPAWNS_WORLD = [(-1.0, -1.0)]
"""


VALID_ENV_SOURCE = """\
import json
from pathlib import Path
import torch
from . import config as C
from . import connected, frontier, gridworld, planner, sensing

IMPORT_STATE = {
    'cache': C.CACHE_DIR,
    'runs': C.RUNS_DIR,
    'map_pgm': C.EVAL_MAP_PGM,
    'map_yaml': C.EVAL_MAP_YAML,
    'spawns': C.SPAWNS_WORLD,
}

class ExploreMARLEnv:
    def __init__(self, num_envs, device='cpu', cell=0.1, map_pgm=None,
                 map_yaml=None, spawns=None, fixed_map=True):
        self.num_envs = num_envs
        self.device = device
        self.cell = cell
        self.map_pgm = map_pgm
        self.map_yaml = map_yaml
        self.spawns = spawns
        self.fixed_map = fixed_map
        self.reset_calls = 0
        self.get_obs_calls = 0
        self.step_called = False
        self._constructed = False
        self.reset()
        self._constructed = True
        self._write_marker()

    def reset(self):
        if self._constructed:
            raise RuntimeError('explicit reset after construction is forbidden')
        self.reset_calls += 1

    def step(self, actions):
        self.step_called = True
        self._write_marker()
        raise RuntimeError('step must not be called')

    def _write_marker(self):
        cache = Path(C.CACHE_DIR)
        cache.mkdir(parents=True, exist_ok=True)
        payload = {
            'import_state': IMPORT_STATE,
            'constructor_state': {
                'cache': C.CACHE_DIR,
                'runs': C.RUNS_DIR,
                'map_pgm_config': C.EVAL_MAP_PGM,
                'map_yaml_config': C.EVAL_MAP_YAML,
                'spawns_config': C.SPAWNS_WORLD,
                'num_envs': self.num_envs,
                'device': self.device,
                'cell': self.cell,
                'map_pgm': self.map_pgm,
                'map_yaml': self.map_yaml,
                'spawns': self.spawns,
                'fixed_map': self.fixed_map,
            },
            'reset_calls': self.reset_calls,
            'get_obs_calls': self.get_obs_calls,
            'step_called': self.step_called,
        }
        (cache / 'fake-runtime-marker.json').write_text(
            json.dumps(payload, sort_keys=True), encoding='utf-8'
        )

    def get_obs(self):
        self.get_obs_calls += 1
        self._write_marker()
        E, R, K = self.num_envs, 4, 32
        cand = torch.zeros(E, R, K, 13, device=self.device)
        cand[..., 4] = 1
        cand[..., 5] = 1
        cand[..., 9] = 1
        mask = torch.ones(E, R, K + 1, dtype=torch.bool, device=self.device)
        global_map = torch.zeros(E, 5, 128, 128, device=self.device)
        scalars = torch.zeros(E, R, 3, device=self.device)
        robot_type = torch.zeros(E, R, 2, device=self.device)
        robot_type[..., 0] = 1
        robot_type[:, -1, 0] = 0
        robot_type[:, -1, 1] = 1
        scan = torch.zeros(E, R, 16, device=self.device)
        return {
            'cand': cand,
            'mask': mask,
            'global_map': global_map,
            'scalars': scalars,
            'robot_type': robot_type,
            'scan': scan,
        }
"""


class SyntheticVendor:
    def __init__(self, test_case: unittest.TestCase, *, mode: str = "valid") -> None:
        self._temporary = tempfile.TemporaryDirectory()
        test_case.addCleanup(self._temporary.cleanup)
        self.repository_root = Path(self._temporary.name) / "repository"
        self.environment_root = self.repository_root / "environment"
        self.rrt_root = self.environment_root / "rrt_marl"
        self.package_root = self.rrt_root / "marl_explore"
        self.package_root.mkdir(parents=True)
        self.map_pgm = self.rrt_root / "map.pgm"
        self.map_yaml = self.rrt_root / "map.yaml"
        self.map_pgm.write_text("P2\n1 1\n255\n254\n", encoding="ascii")
        self.map_yaml.write_text("resolution: 0.1\n", encoding="ascii")
        (self.package_root / "__init__.py").write_text("", encoding="utf-8")
        (self.package_root / "config.py").write_text(CONFIG_SOURCE, encoding="utf-8")
        for name in ("connected", "frontier", "gridworld", "planner", "sensing"):
            (self.package_root / f"{name}.py").write_text(
                f"NAME = {name!r}\n", encoding="utf-8"
            )
        (self.package_root / "env_skrl.py").write_text(
            "raise RuntimeError('env_skrl must never be imported')\n", encoding="utf-8"
        )
        env_source = VALID_ENV_SOURCE
        if mode == "constructor_failure":
            env_source = VALID_ENV_SOURCE.replace(
                "self._write_marker()\n\n    def reset",
                "self._write_marker()\n        raise RuntimeError('synthetic constructor failure')\n\n    def reset",
                1,
            )
        elif mode == "schema_failure":
            env_source = VALID_ENV_SOURCE.replace(
                "'scan': scan,\n        }",
                "'scan': scan,\n            'unexpected': scan,\n        }",
                1,
            )
        elif mode == "missing_class":
            env_source = """\
from . import config as C
from . import connected, frontier, gridworld, planner, sensing
NO_ENVIRONMENT_CLASS = True
"""
        elif mode == "wrong_class_module":
            (self.package_root / "helper.py").write_text(
                "class ExploreMARLEnv:\n    pass\n", encoding="utf-8"
            )
            env_source = """\
from . import config as C
from . import connected, frontier, gridworld, planner, sensing
from .helper import ExploreMARLEnv
"""
        elif mode == "outside_origin":
            outside = self.repository_root / "outside_bad.py"
            outside.write_text("", encoding="utf-8")
            env_source = VALID_ENV_SOURCE.replace(
                "IMPORT_STATE = {",
                "import sys\nimport types\nbad = types.ModuleType('marl_explore.bad')\n"
                f"bad.__file__ = {str(outside)!r}\n"
                "sys.modules['marl_explore.bad'] = bad\n\nIMPORT_STATE = {",
                1,
            )
        (self.package_root / "env.py").write_text(env_source, encoding="utf-8")
        self.outputs = self.repository_root / "project_outputs"

    def make_boundary(
        self,
        *,
        output_root: Path | None = None,
        map_inputs: tuple[Path, ...] | None = None,
    ):
        root = output_root or self.outputs
        maps = map_inputs or (self.map_pgm, self.map_yaml)
        return VendorAdapterConfig(
            repository_root=self.repository_root.resolve(),
            environment_root=self.environment_root,
            map_inputs=maps,
            mutable_outputs=MutableOutputRoots(
                cache=root / "cache",
                runs=root / "runs",
                checkpoints=root / "checkpoints",
                results=root / "results",
                plots=root / "plots",
                temporary=root / "temporary",
            ),
        ).resolve_and_validate()

    def make_config(
        self,
        *,
        device: str = "cpu",
        output_root: Path | None = None,
    ) -> VendorResetConfig:
        return VendorResetConfig(
            boundary=self.make_boundary(output_root=output_root),
            map_pgm=self.map_pgm.resolve(),
            map_yaml=self.map_yaml.resolve(),
            spawns=((8.0, 0.0), (8.0, 2.7), (8.0, -2.5), (8.0, -5.0)),
            num_envs=1,
            device=device,
            cell=0.1,
            expected_robot_count=4,
            expected_candidate_count=32,
        )

    def marker(self, output_root: Path | None = None) -> dict[str, object]:
        root = output_root or self.outputs
        return json.loads(
            (root / "cache" / "fake-runtime-marker.json").read_text(encoding="utf-8")
        )

    def vendor_fingerprint(self) -> tuple[tuple[str, bytes], ...]:
        return tuple(
            (path.relative_to(self.environment_root).as_posix(), path.read_bytes())
            for path in sorted(self.environment_root.rglob("*"))
            if path.is_file()
        )


def loaded_vendor_modules() -> list[str]:
    return sorted(
        name
        for name in sys.modules
        if name == "marl_explore" or name.startswith("marl_explore.")
    )


class VendorResetRuntimeTests(unittest.TestCase):
    def tearDown(self) -> None:
        for name in loaded_vendor_modules():
            sys.modules.pop(name, None)

    def assert_process_state(
        self,
        original_path: list[str],
        marl_present: bool,
        marl_value: str | None,
        bytecode: bool,
    ) -> None:
        self.assertEqual(sys.path, original_path)
        self.assertEqual("MARL_BASE" in os.environ, marl_present)
        self.assertEqual(os.environ.get("MARL_BASE"), marl_value)
        self.assertEqual(sys.dont_write_bytecode, bytecode)
        self.assertEqual(loaded_vendor_modules(), [])

    def test_public_error_hierarchy(self) -> None:
        for error in (
            VendorRuntimeConfigError,
            VendorImportConflictError,
            VendorModuleOriginError,
            VendorResetConstructionError,
        ):
            with self.subTest(error=error.__name__):
                self.assertTrue(issubclass(error, VendorRuntimeError))

    def test_valid_fake_vendor_import_and_reset_snapshot(self) -> None:
        fixture = SyntheticVendor(self)
        result = capture_snapshot(fixture.make_config())
        self.assertIsInstance(result, VendorResetSnapshotResult)
        self.assertEqual(result.snapshot.batch_size, 1)
        self.assertEqual(result.snapshot.robot_count, 4)
        self.assertEqual(result.snapshot.candidate_count, 32)

    def test_returned_snapshot_shapes(self) -> None:
        result = capture_snapshot(SyntheticVendor(self).make_config())
        expected = {
            "pair_features": (1, 4, 32, 6),
            "candidate_features": (1, 32, 4),
            "candidate_slot_mask": (1, 32),
            "candidate_valid_mask": (1, 4, 32),
            "map_features": (1, 4, 128, 128),
            "scalars": (1, 4, 3),
            "robot_type": (1, 4, 2),
            "scan": (1, 4, 16),
        }
        for field, shape in expected.items():
            with self.subTest(field=field):
                self.assertEqual(tuple(getattr(result.snapshot, field).shape), shape)

    def test_config_is_patched_before_env_import_and_during_construction(self) -> None:
        fixture = SyntheticVendor(self)
        config = fixture.make_config()
        capture_snapshot(config)
        marker = fixture.marker()
        expected_cache = str(config.boundary.mutable_outputs.cache)
        expected_runs = str(config.boundary.mutable_outputs.runs)
        for state_name in ("import_state", "constructor_state"):
            state = marker[state_name]
            self.assertEqual(state["cache"], expected_cache)
            self.assertEqual(state["runs"], expected_runs)
        constructor = marker["constructor_state"]
        self.assertEqual(constructor["map_pgm"], str(config.map_pgm))
        self.assertEqual(constructor["map_yaml"], str(config.map_yaml))
        self.assertEqual(constructor["spawns"], [list(pair) for pair in config.spawns])
        self.assertTrue(constructor["fixed_map"])

    def test_cache_marker_is_project_owned_and_vendor_tree_is_unchanged(self) -> None:
        fixture = SyntheticVendor(self)
        before = fixture.vendor_fingerprint()
        config = fixture.make_config()
        capture_snapshot(config)
        self.assertTrue((config.boundary.mutable_outputs.cache / "fake-runtime-marker.json").is_file())
        self.assertEqual(fixture.vendor_fingerprint(), before)

    def test_unused_mutable_roots_remain_absent(self) -> None:
        fixture = SyntheticVendor(self)
        config = fixture.make_config()
        capture_snapshot(config)
        for name in ("runs", "checkpoints", "results", "plots", "temporary"):
            with self.subTest(name=name):
                self.assertFalse(getattr(config.boundary.mutable_outputs, name).exists())

    def test_sys_path_is_restored_exactly(self) -> None:
        fixture = SyntheticVendor(self)
        before = list(sys.path)
        capture_snapshot(fixture.make_config())
        self.assertEqual(sys.path, before)

    def test_marl_base_restored_when_initially_absent(self) -> None:
        fixture = SyntheticVendor(self)
        old_present = "MARL_BASE" in os.environ
        old_value = os.environ.get("MARL_BASE")
        os.environ.pop("MARL_BASE", None)
        try:
            capture_snapshot(fixture.make_config())
            self.assertNotIn("MARL_BASE", os.environ)
        finally:
            if old_present:
                os.environ["MARL_BASE"] = old_value or ""
            else:
                os.environ.pop("MARL_BASE", None)

    def test_marl_base_restored_when_initially_present(self) -> None:
        fixture = SyntheticVendor(self)
        old_present = "MARL_BASE" in os.environ
        old_value = os.environ.get("MARL_BASE")
        os.environ["MARL_BASE"] = "sentinel-before-task007"
        try:
            capture_snapshot(fixture.make_config())
            self.assertEqual(os.environ["MARL_BASE"], "sentinel-before-task007")
        finally:
            if old_present:
                os.environ["MARL_BASE"] = old_value or ""
            else:
                os.environ.pop("MARL_BASE", None)

    def test_bytecode_state_is_restored(self) -> None:
        fixture = SyntheticVendor(self)
        original = sys.dont_write_bytecode
        sys.dont_write_bytecode = False
        try:
            capture_snapshot(fixture.make_config())
            self.assertFalse(sys.dont_write_bytecode)
        finally:
            sys.dont_write_bytecode = original

    def test_vendor_modules_removed_after_success(self) -> None:
        capture_snapshot(SyntheticVendor(self).make_config())
        self.assertEqual(loaded_vendor_modules(), [])

    def test_vendor_modules_removed_after_constructor_failure(self) -> None:
        fixture = SyntheticVendor(self, mode="constructor_failure")
        with self.assertRaisesRegex(VendorResetConstructionError, "construction failed"):
            capture_snapshot(fixture.make_config())
        self.assertEqual(loaded_vendor_modules(), [])

    def test_vendor_modules_removed_after_snapshot_schema_failure(self) -> None:
        fixture = SyntheticVendor(self, mode="schema_failure")
        with self.assertRaises(snapshot_module.VendorObservationSchemaError):
            capture_snapshot(fixture.make_config())
        self.assertEqual(loaded_vendor_modules(), [])

    def test_preloaded_conflicting_vendor_module_is_rejected(self) -> None:
        fixture = SyntheticVendor(self)
        conflict = ModuleType("marl_explore")
        conflict.__file__ = str(fixture.repository_root / "conflict.py")
        sys.modules["marl_explore"] = conflict
        with self.assertRaisesRegex(VendorImportConflictError, "preloaded"):
            capture_snapshot(fixture.make_config())

    def test_loaded_module_outside_expected_origin_is_rejected(self) -> None:
        fixture = SyntheticVendor(self, mode="outside_origin")
        with self.assertRaisesRegex(VendorModuleOriginError, "outside the verified package"):
            capture_snapshot(fixture.make_config())
        self.assertEqual(loaded_vendor_modules(), [])

    def test_missing_vendor_config_is_rejected(self) -> None:
        fixture = SyntheticVendor(self)
        config = fixture.make_config()
        (fixture.package_root / "config.py").unlink()
        with self.assertRaisesRegex(VendorRuntimeConfigError, "marl_explore.config"):
            capture_snapshot(config)

    def test_missing_vendor_env_is_rejected(self) -> None:
        fixture = SyntheticVendor(self)
        config = fixture.make_config()
        (fixture.package_root / "env.py").unlink()
        with self.assertRaisesRegex(VendorResetConstructionError, "marl_explore.env"):
            capture_snapshot(config)

    def test_missing_environment_class_is_rejected(self) -> None:
        fixture = SyntheticVendor(self, mode="missing_class")
        with self.assertRaisesRegex(VendorResetConstructionError, "ExploreMARLEnv"):
            capture_snapshot(fixture.make_config())

    def test_wrong_environment_class_module_is_rejected(self) -> None:
        fixture = SyntheticVendor(self, mode="wrong_class_module")
        with self.assertRaisesRegex(VendorModuleOriginError, "must be defined"):
            capture_snapshot(fixture.make_config())

    def test_env_skrl_is_never_imported(self) -> None:
        result = capture_snapshot(SyntheticVendor(self).make_config())
        names = {name for name, _ in result.module_origins}
        self.assertNotIn("marl_explore.env_skrl", names)

    def test_external_step_is_never_called(self) -> None:
        fixture = SyntheticVendor(self)
        capture_snapshot(fixture.make_config())
        self.assertFalse(fixture.marker()["step_called"])

    def test_reset_is_constructor_internal_only_and_get_obs_called_once(self) -> None:
        fixture = SyntheticVendor(self)
        capture_snapshot(fixture.make_config())
        marker = fixture.marker()
        self.assertEqual(marker["reset_calls"], 1)
        self.assertEqual(marker["get_obs_calls"], 1)

    def test_invalid_map_membership_is_rejected(self) -> None:
        fixture = SyntheticVendor(self)
        outside = fixture.repository_root / "outside.pgm"
        outside.write_text("P2\n1 1\n255\n254\n", encoding="ascii")
        config = replace(fixture.make_config(), map_pgm=outside)
        with self.assertRaises(VendorRuntimeConfigError):
            capture_snapshot(config)

    def test_invalid_map_suffix_is_rejected(self) -> None:
        fixture = SyntheticVendor(self)
        wrong = fixture.rrt_root / "map.txt"
        wrong.write_text("not pgm", encoding="ascii")
        boundary = fixture.make_boundary(map_inputs=(wrong, fixture.map_yaml))
        config = replace(fixture.make_config(), boundary=boundary, map_pgm=wrong)
        with self.assertRaisesRegex(VendorRuntimeConfigError, "pgm suffix"):
            capture_snapshot(config)

    def test_invalid_num_envs_is_rejected(self) -> None:
        config = replace(SyntheticVendor(self).make_config(), num_envs=0)
        with self.assertRaisesRegex(VendorRuntimeConfigError, "num_envs"):
            capture_snapshot(config)

    def test_invalid_expected_counts_are_rejected(self) -> None:
        fixture = SyntheticVendor(self)
        for field in ("expected_robot_count", "expected_candidate_count"):
            with self.subTest(field=field):
                with self.assertRaisesRegex(VendorRuntimeConfigError, field):
                    capture_snapshot(replace(fixture.make_config(), **{field: 0}))

    def test_invalid_device_string_is_rejected(self) -> None:
        config = replace(SyntheticVendor(self).make_config(), device="  ")
        with self.assertRaisesRegex(VendorRuntimeConfigError, "device"):
            capture_snapshot(config)

    def test_invalid_cell_values_are_rejected(self) -> None:
        fixture = SyntheticVendor(self)
        for value in (0.0, -0.1, float("nan"), float("inf"), True):
            with self.subTest(value=value):
                with self.assertRaisesRegex(VendorRuntimeConfigError, "cell"):
                    capture_snapshot(replace(fixture.make_config(), cell=value))

    def test_spawn_count_mismatch_is_rejected(self) -> None:
        config = SyntheticVendor(self).make_config()
        config = replace(config, spawns=config.spawns[:-1])
        with self.assertRaisesRegex(VendorRuntimeConfigError, "expected_robot_count"):
            capture_snapshot(config)

    def test_non_finite_spawn_coordinate_is_rejected(self) -> None:
        config = SyntheticVendor(self).make_config()
        spawns = ((float("nan"), 0.0),) + config.spawns[1:]
        with self.assertRaisesRegex(VendorRuntimeConfigError, "finite"):
            capture_snapshot(replace(config, spawns=spawns))

    def test_two_sequential_calls_use_independent_outputs_and_clean_modules(self) -> None:
        fixture = SyntheticVendor(self)
        first_root = fixture.repository_root / "first_outputs"
        second_root = fixture.repository_root / "second_outputs"
        first = capture_snapshot(fixture.make_config(output_root=first_root))
        self.assertEqual(loaded_vendor_modules(), [])
        second = capture_snapshot(fixture.make_config(output_root=second_root))
        self.assertEqual(loaded_vendor_modules(), [])
        self.assertNotEqual(first.cache_root, second.cache_root)
        self.assertTrue((first.cache_root / "fake-runtime-marker.json").is_file())
        self.assertTrue((second.cache_root / "fake-runtime-marker.json").is_file())

    def test_failure_cleanup_restores_all_process_state(self) -> None:
        fixture = SyntheticVendor(self, mode="constructor_failure")
        original_path = list(sys.path)
        original_present = "MARL_BASE" in os.environ
        original_value = os.environ.get("MARL_BASE")
        original_bytecode = sys.dont_write_bytecode
        with self.assertRaises(VendorResetConstructionError):
            capture_snapshot(fixture.make_config())
        self.assert_process_state(
            original_path,
            original_present,
            original_value,
            original_bytecode,
        )

    def test_result_exposes_no_raw_environment_and_survives_module_cleanup(self) -> None:
        result = capture_snapshot(SyntheticVendor(self).make_config())
        self.assertEqual(
            {field.name for field in fields(result)},
            {
                "snapshot",
                "module_origins",
                "source_observation_shapes",
                "source_observation_dtypes",
                "source_observation_device",
                "cache_root",
                "runs_root",
            },
        )
        self.assertEqual(loaded_vendor_modules(), [])
        self.assertEqual(result.snapshot.pair_features.sum().item(), 256.0)

    def test_module_origins_are_sorted_and_inside_fake_vendor_root(self) -> None:
        fixture = SyntheticVendor(self)
        result = capture_snapshot(fixture.make_config())
        self.assertEqual(result.module_origins, tuple(sorted(result.module_origins)))
        for name, origin in result.module_origins:
            with self.subTest(name=name):
                Path(origin).relative_to(fixture.package_root.resolve())

    def test_cpu_observation_dtype_and_device_are_preserved(self) -> None:
        result = capture_snapshot(SyntheticVendor(self).make_config(device="cpu"))
        self.assertEqual(result.source_observation_device, "cpu")
        self.assertEqual(result.snapshot.device.type, "cpu")
        self.assertEqual(result.snapshot.dtype, torch.float32)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is not available")
    def test_cuda_observation_dtype_and_device_are_preserved(self) -> None:
        result = capture_snapshot(SyntheticVendor(self).make_config(device="cuda:0"))
        self.assertEqual(result.source_observation_device, "cuda:0")
        self.assertEqual(result.snapshot.device.type, "cuda")
        self.assertEqual(result.snapshot.dtype, torch.float32)

    def test_static_no_step_reset_commit_or_tentative_calls(self) -> None:
        tree = ast.parse((ADAPTER_DIR / "runtime_reset.py").read_text(encoding="utf-8"))
        forbidden = {"step", "reset", "commit_one", "apply_tentative", "_refresh_candidates"}
        calls = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in forbidden:
                    calls.append(node.func.attr)
        self.assertEqual(calls, [])

    def test_static_no_prohibited_imports(self) -> None:
        tree = ast.parse((ADAPTER_DIR / "runtime_reset.py").read_text(encoding="utf-8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.lower() for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.lower())
        for forbidden in ("marl_explore.env_skrl", "skrl", "isaaclab", "isaacsim", "scipy"):
            with self.subTest(forbidden=forbidden):
                self.assertFalse(any(name == forbidden or name.startswith(forbidden + ".") for name in imports))

    def test_static_no_training_output_plot_or_subprocess_calls(self) -> None:
        source = (ADAPTER_DIR / "runtime_reset.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        forbidden_calls = {
            "save", "write_text", "write_bytes", "open", "run", "popen",
            "check_call", "check_output", "savefig", "plot", "evaluate", "train",
        }
        observed = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in forbidden_calls:
                    observed.append(node.func.id)
                elif isinstance(node.func, ast.Attribute) and node.func.attr in forbidden_calls:
                    observed.append(node.func.attr)
        self.assertEqual(observed, [])

    def test_static_has_no_permanent_sys_path_assignment(self) -> None:
        tree = ast.parse((ADAPTER_DIR / "runtime_reset.py").read_text(encoding="utf-8"))
        direct_assignments = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if (
                        isinstance(target, ast.Attribute)
                        and isinstance(target.value, ast.Name)
                        and target.value.id == "sys"
                        and target.attr == "path"
                    ):
                        direct_assignments.append(node.lineno)
        self.assertEqual(direct_assignments, [])


if __name__ == "__main__":
    unittest.main()
