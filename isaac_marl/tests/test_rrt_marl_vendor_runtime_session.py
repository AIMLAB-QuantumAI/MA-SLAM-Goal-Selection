"""Synthetic tests for the persistent TASK-008 vendor session."""

from __future__ import annotations

import ast
from dataclasses import fields
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
import uuid

import torch


PROJECT_PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "isaac_marl"
ADAPTER_DIR = PROJECT_PACKAGE_ROOT / "integrations" / "rrt_marl_vendor"
ASSIGNMENT_DIR = PROJECT_PACKAGE_ROOT / "goal_assignment"
ROOT_PACKAGE = "task008_project"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


_namespace(ROOT_PACKAGE, PROJECT_PACKAGE_ROOT)
_namespace(f"{ROOT_PACKAGE}.integrations", PROJECT_PACKAGE_ROOT / "integrations")
_namespace(f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor", ADAPTER_DIR)
_namespace(f"{ROOT_PACKAGE}.goal_assignment", ASSIGNMENT_DIR)


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


matching_module = _load(
    f"{ROOT_PACKAGE}.goal_assignment.matching_problem",
    ASSIGNMENT_DIR / "matching_problem.py",
)
boundary_module = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.boundary",
    ADAPTER_DIR / "boundary.py",
)
snapshot_module = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.observation_snapshot",
    ADAPTER_DIR / "observation_snapshot.py",
)
reset_module = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.runtime_reset",
    ADAPTER_DIR / "runtime_reset.py",
)
session_module = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.runtime_session",
    ADAPTER_DIR / "runtime_session.py",
)

MutableOutputRoots = boundary_module.MutableOutputRoots
VendorAdapterConfig = boundary_module.VendorAdapterConfig
VendorResetConfig = reset_module.VendorResetConfig
DecodedExternalActions = matching_module.DecodedExternalActions
VendorEnvironmentSession = session_module.VendorEnvironmentSession
VendorActionValidationError = session_module.VendorActionValidationError
VendorSessionConflictError = session_module.VendorSessionConflictError
VendorSessionStateError = session_module.VendorSessionStateError
VendorStepExecutionError = session_module.VendorStepExecutionError
VendorStepSchemaError = session_module.VendorStepSchemaError
open_session = session_module.open_vendor_environment_session


CONFIG_SOURCE = """\
from pathlib import Path
BASE = Path(__file__).resolve().parents[1]
CACHE_DIR = str(BASE / 'vendor-default-cache')
RUNS_DIR = str(BASE / 'vendor-default-runs')
EVAL_MAP_PGM = str(BASE / 'default.pgm')
EVAL_MAP_YAML = str(BASE / 'default.yaml')
SPAWNS_WORLD = [(-1.0, -1.0)]
"""


ENV_SOURCE = """\
import importlib
import json
from pathlib import Path
import torch
from . import config as C
from . import connected, frontier, gridworld, planner, sensing

PROBE = importlib.import_module(__PROBE_NAME__)
PROBE.state['import_state'] = {
    'cache': C.CACHE_DIR,
    'runs': C.RUNS_DIR,
    'map_pgm': C.EVAL_MAP_PGM,
    'map_yaml': C.EVAL_MAP_YAML,
    'spawns': C.SPAWNS_WORLD,
}
PROBE.state['config_ref'] = C

def make_obs(E, R, K, device, marker=0.0):
    cand = torch.zeros(E, R, K, 13, device=device)
    cand[..., 3] = marker
    cand[..., 4] = 1
    cand[..., 5] = 1
    cand[..., 9] = 1
    mask = torch.ones(E, R, K + 1, dtype=torch.bool, device=device)
    mask[..., 0] = False
    global_map = torch.zeros(E, 5, 128, 128, device=device)
    scalars = torch.zeros(E, R, 3, device=device)
    scalars[..., 0] = marker
    robot_type = torch.zeros(E, R, 2, device=device)
    robot_type[..., 0] = 1
    robot_type[:, -1, 0] = 0
    robot_type[:, -1, 1] = 1
    scan = torch.zeros(E, R, 16, device=device)
    obs = {'cand': cand, 'mask': mask, 'global_map': global_map,
           'scalars': scalars, 'robot_type': robot_type, 'scan': scan}
    PROBE.state['last_external_observation'] = obs
    return obs

class ExploreMARLEnv:
    def __init__(self, num_envs, device='cpu', cell=0.1, map_pgm=None,
                 map_yaml=None, spawns=None, fixed_map=True):
        self.E = num_envs
        self.R = 4
        self.K = 32
        self.device = device
        self._constructed = False
        PROBE.state['constructor_count'] = PROBE.state.get('constructor_count', 0) + 1
        PROBE.state['constructor_state'] = {
            'cache': C.CACHE_DIR, 'runs': C.RUNS_DIR,
            'map_pgm_config': C.EVAL_MAP_PGM,
            'map_yaml_config': C.EVAL_MAP_YAML,
            'spawns_config': C.SPAWNS_WORLD,
            'num_envs': num_envs, 'device': device, 'cell': cell,
            'map_pgm': map_pgm, 'map_yaml': map_yaml,
            'spawns': spawns, 'fixed_map': fixed_map,
        }
        self.reset()
        self._constructed = True
        cache = Path(C.CACHE_DIR)
        cache.mkdir(parents=True, exist_ok=True)
        (cache / 'fake-session-cache.json').write_text(
            json.dumps({'constructor_count': PROBE.state['constructor_count']}),
            encoding='utf-8')

    def reset(self):
        if self._constructed:
            PROBE.state['explicit_reset_count'] += 1
            raise RuntimeError('project explicit reset is forbidden')
        PROBE.state['constructor_internal_reset_count'] += 1

    def get_obs(self):
        PROBE.state['project_get_obs_count'] += 1
        return make_obs(self.E, self.R, self.K, self.device, 0.0)

    def commit_one(self, *args):
        PROBE.state['commit_count'] += 1
        raise RuntimeError('commit_one is forbidden')

    def apply_tentative(self, *args):
        PROBE.state['tentative_count'] += 1
        raise RuntimeError('apply_tentative is forbidden')

    def step(self, actions):
        PROBE.state['step_count'] += 1
        PROBE.state['received_actions_before_mutation'] = actions.clone()
        if PROBE.state.get('mutate_received_actions'):
            actions.fill_(0)
        mode = PROBE.state.get('mode', 'valid')
        if mode == 'step_exception':
            raise RuntimeError('synthetic external step failure')
        marker = 0.75 if mode == 'done' else 0.25
        obs = make_obs(self.E, self.R, self.K, self.device, marker)
        reward = torch.full((self.E, self.R), -0.25, device=self.device)
        terminated = torch.zeros(self.E, dtype=torch.bool, device=self.device)
        truncated = torch.zeros(self.E, dtype=torch.bool, device=self.device)
        coverage = torch.full((self.E,), 0.4, device=self.device)
        delta = torch.zeros(self.E, device=self.device)
        dist = torch.zeros(self.E, self.R, device=self.device)
        collided = torch.zeros(self.E, self.R, dtype=torch.bool, device=self.device)
        frontiers = torch.ones(self.E, dtype=torch.bool, device=self.device)
        if mode == 'done':
            terminated[0] = True
            coverage[0] = 0.95
            delta[0] = 1.5
        info = {'coverage': coverage, 'delta_area': delta, 'dist': dist,
                'collided': collided, 'frontiers_exist': frontiers}
        if mode == 'bad_return_length':
            return obs, reward
        if mode == 'missing_info':
            info.pop('dist')
        elif mode == 'extra_info':
            info['extra'] = coverage
        elif mode == 'reward_shape':
            reward = reward[:, :3]
        elif mode == 'reward_dtype':
            reward = reward.long()
        elif mode == 'reward_nonfinite':
            reward[0, 0] = float('nan')
        elif mode == 'terminated_shape':
            terminated = terminated[:, None]
        elif mode == 'terminated_dtype':
            terminated = terminated.float()
        elif mode == 'truncated_shape':
            truncated = truncated[:, None]
        elif mode == 'truncated_dtype':
            truncated = truncated.float()
        elif mode == 'coverage_shape':
            info['coverage'] = coverage[:, None]
        elif mode == 'coverage_dtype':
            info['coverage'] = coverage.double()
        elif mode == 'coverage_nonfinite':
            info['coverage'][0] = float('inf')
        elif mode == 'coverage_range':
            info['coverage'][0] = 1.5
        elif mode == 'delta_shape':
            info['delta_area'] = delta[:, None]
        elif mode == 'delta_dtype':
            info['delta_area'] = delta.double()
        elif mode == 'delta_nonfinite':
            info['delta_area'][0] = float('nan')
        elif mode == 'delta_negative':
            info['delta_area'][0] = -1
        elif mode == 'dist_shape':
            info['dist'] = dist[:, :3]
        elif mode == 'dist_dtype':
            info['dist'] = dist.double()
        elif mode == 'dist_nonfinite':
            info['dist'][0, 0] = float('inf')
        elif mode == 'dist_negative':
            info['dist'][0, 0] = -1
        elif mode == 'collided_shape':
            info['collided'] = collided[:, :3]
        elif mode == 'collided_dtype':
            info['collided'] = collided.float()
        elif mode == 'frontiers_shape':
            info['frontiers_exist'] = frontiers[:, None]
        elif mode == 'frontiers_dtype':
            info['frontiers_exist'] = frontiers.float()
        elif mode == 'observation_bad':
            obs['unexpected'] = obs['scan']
        elif mode == 'reward_cpu':
            reward = reward.cpu()
        PROBE.state['external_return'] = {
            'observation': obs, 'reward': reward, 'terminated': terminated,
            'truncated': truncated, 'info': info,
        }
        return obs, reward, terminated, truncated, info
"""


def _vendor_modules() -> list[str]:
    return sorted(
        name
        for name in sys.modules
        if name == "marl_explore" or name.startswith("marl_explore.")
    )


class SyntheticVendor:
    def __init__(self, test: unittest.TestCase) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        test.addCleanup(self._temporary.cleanup)
        self.repository_root = Path(self._temporary.name) / "repository"
        self.environment_root = self.repository_root / "environment"
        self.rrt_root = self.environment_root / "rrt_marl"
        self.package_root = self.rrt_root / "marl_explore"
        self.package_root.mkdir(parents=True)
        self.map_pgm = self.rrt_root / "map.pgm"
        self.map_yaml = self.rrt_root / "map.yaml"
        self.map_pgm.write_text("P2\n1 1\n255\n254\n", encoding="ascii")
        self.map_yaml.write_text("resolution: 0.1\n", encoding="ascii")
        self.probe_name = f"task008_probe_{uuid.uuid4().hex}"
        self.probe = ModuleType(self.probe_name)
        self.probe.state = {
            "mode": "valid",
            "constructor_count": 0,
            "constructor_internal_reset_count": 0,
            "project_get_obs_count": 0,
            "step_count": 0,
            "explicit_reset_count": 0,
            "commit_count": 0,
            "tentative_count": 0,
        }
        sys.modules[self.probe_name] = self.probe
        test.addCleanup(sys.modules.pop, self.probe_name, None)
        (self.package_root / "__init__.py").write_text("", encoding="utf-8")
        (self.package_root / "config.py").write_text(CONFIG_SOURCE, encoding="utf-8")
        for name in ("connected", "frontier", "gridworld", "planner", "sensing"):
            (self.package_root / f"{name}.py").write_text(
                f"NAME = {name!r}\n", encoding="utf-8"
            )
        (self.package_root / "env_skrl.py").write_text(
            "raise RuntimeError('env_skrl must never be imported')\n",
            encoding="utf-8",
        )
        (self.package_root / "env.py").write_text(
            ENV_SOURCE.replace("__PROBE_NAME__", repr(self.probe_name)),
            encoding="utf-8",
        )
        self.outputs = self.repository_root / "project_outputs"

    def config(self, *, device: str = "cpu", output_root: Path | None = None):
        outputs = output_root or self.outputs
        boundary = VendorAdapterConfig(
            repository_root=self.repository_root.resolve(),
            environment_root=self.environment_root,
            map_inputs=(self.map_pgm, self.map_yaml),
            mutable_outputs=MutableOutputRoots(
                cache=outputs / "cache",
                runs=outputs / "runs",
                checkpoints=outputs / "checkpoints",
                results=outputs / "results",
                plots=outputs / "plots",
                temporary=outputs / "temporary",
            ),
        ).resolve_and_validate()
        return VendorResetConfig(
            boundary=boundary,
            map_pgm=self.map_pgm.resolve(),
            map_yaml=self.map_yaml.resolve(),
            spawns=((8.0, 0.0), (8.0, 2.7), (8.0, -2.5), (8.0, -5.0)),
            num_envs=1,
            device=device,
            cell=0.1,
            expected_robot_count=4,
            expected_candidate_count=32,
        )

    def fingerprint(self) -> tuple[tuple[str, bytes], ...]:
        return tuple(
            (path.relative_to(self.environment_root).as_posix(), path.read_bytes())
            for path in sorted(self.environment_root.rglob("*"))
            if path.is_file()
        )

    def all_idle(self, *, device: str = "cpu") -> object:
        actions = torch.full((1, 4), 32, dtype=torch.int64, device=device)
        return DecodedExternalActions(actions=actions, idle_mask=actions == 32)


class SessionTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._path = list(sys.path)
        self._marl_present = "MARL_BASE" in os.environ
        self._marl_value = os.environ.get("MARL_BASE")
        self._bytecode = sys.dont_write_bytecode

    def tearDown(self) -> None:
        active = session_module._ACTIVE_SESSION
        if isinstance(active, VendorEnvironmentSession):
            try:
                active.close()
            except Exception:
                pass
        session_module._ACTIVE_SESSION = None
        for name in _vendor_modules():
            sys.modules.pop(name, None)
        sys.path[:] = self._path
        if self._marl_present:
            os.environ["MARL_BASE"] = self._marl_value or ""
        else:
            os.environ.pop("MARL_BASE", None)
        sys.dont_write_bytecode = self._bytecode

    def open(self, fixture: SyntheticVendor, *, device: str = "cpu"):
        return open_session(fixture.config(device=device))


class SessionOpenLifetimeTests(SessionTestCase):
    def test_public_error_hierarchy_and_shared_lock_identity(self) -> None:
        for error in (
            session_module.VendorSessionConfigError,
            session_module.VendorSessionConflictError,
            session_module.VendorSessionStateError,
            session_module.VendorActionValidationError,
            session_module.VendorStepExecutionError,
            session_module.VendorStepSchemaError,
            session_module.VendorSessionCleanupError,
        ):
            self.assertTrue(issubclass(error, session_module.VendorSessionError))
        self.assertIs(session_module._RUNTIME_LOCK, reset_module._RUNTIME_LOCK)

    def test_valid_open_lifetime_and_constructor_counters(self) -> None:
        fixture = SyntheticVendor(self)
        session = self.open(fixture)
        self.assertEqual(fixture.probe.state["constructor_count"], 1)
        self.assertEqual(fixture.probe.state["constructor_internal_reset_count"], 1)
        self.assertEqual(fixture.probe.state["project_get_obs_count"], 1)
        self.assertEqual(fixture.probe.state["step_count"], 0)
        self.assertEqual(session.current_decision.decision_id, 0)
        session.close()

    def test_modules_origins_and_config_remain_active_while_open(self) -> None:
        fixture = SyntheticVendor(self)
        config = fixture.config()
        session = open_session(config)
        names = set(_vendor_modules())
        self.assertTrue({"marl_explore", "marl_explore.config", "marl_explore.env"} <= names)
        self.assertNotIn("marl_explore.env_skrl", names)
        for name, origin in session.metadata.module_origins:
            with self.subTest(name=name):
                Path(origin).resolve().relative_to(fixture.package_root.resolve())
        config_ref = fixture.probe.state["config_ref"]
        self.assertEqual(Path(config_ref.CACHE_DIR), config.boundary.mutable_outputs.cache)
        self.assertEqual(Path(config_ref.RUNS_DIR), config.boundary.mutable_outputs.runs)
        session.close()

    def test_import_scope_restored_immediately_and_bytecode_suppressed_until_close(self) -> None:
        fixture = SyntheticVendor(self)
        before_path = list(sys.path)
        before_present = "MARL_BASE" in os.environ
        before_value = os.environ.get("MARL_BASE")
        before_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = False
        session = self.open(fixture)
        self.assertEqual(sys.path, before_path)
        self.assertEqual("MARL_BASE" in os.environ, before_present)
        self.assertEqual(os.environ.get("MARL_BASE"), before_value)
        self.assertTrue(sys.dont_write_bytecode)
        session.close()
        self.assertFalse(sys.dont_write_bytecode)
        sys.dont_write_bytecode = before_bytecode

    def test_only_one_active_session_and_preloaded_conflict(self) -> None:
        first_fixture = SyntheticVendor(self)
        second_fixture = SyntheticVendor(self)
        first = self.open(first_fixture)
        with self.assertRaises(VendorSessionConflictError):
            self.open(second_fixture)
        first.close()
        conflict = ModuleType("marl_explore")
        conflict.__file__ = str(second_fixture.repository_root / "bad.py")
        sys.modules["marl_explore"] = conflict
        with self.assertRaises(VendorSessionConflictError):
            self.open(second_fixture)

    def test_metadata_has_only_immutable_public_fields_and_no_vendor_object(self) -> None:
        fixture = SyntheticVendor(self)
        session = self.open(fixture)
        self.assertEqual(
            {field.name for field in fields(session.metadata)},
            {
                "module_origins", "cache_root", "runs_root", "batch_size",
                "robot_count", "candidate_count", "source_observation_device",
            },
        )
        for value in vars(session.metadata).values():
            self.assertNotIsInstance(value, ModuleType)
            self.assertNotEqual(type(value).__name__, "ExploreMARLEnv")
        session.close()

    def test_fake_cache_is_project_owned_and_vendor_tree_unchanged(self) -> None:
        fixture = SyntheticVendor(self)
        before = fixture.fingerprint()
        config = fixture.config()
        session = open_session(config)
        self.assertTrue((config.boundary.mutable_outputs.cache / "fake-session-cache.json").is_file())
        self.assertEqual(fixture.fingerprint(), before)
        for name in ("runs", "checkpoints", "results", "plots", "temporary"):
            self.assertFalse(getattr(config.boundary.mutable_outputs, name).exists())
        session.close()
        self.assertTrue(config.boundary.mutable_outputs.cache.exists())

    def test_two_sequential_sessions_and_context_manager_cleanup(self) -> None:
        fixture = SyntheticVendor(self)
        with open_session(fixture.config(output_root=fixture.repository_root / "one")) as first:
            self.assertEqual(first.current_decision.decision_id, 0)
        self.assertEqual(_vendor_modules(), [])
        with open_session(fixture.config(output_root=fixture.repository_root / "two")) as second:
            self.assertEqual(second.current_decision.decision_id, 0)
        self.assertEqual(_vendor_modules(), [])
        self.assertEqual(fixture.probe.state["constructor_count"], 2)


class SnapshotAndDecisionTests(SessionTestCase):
    def test_initial_public_snapshot_shapes_and_storage_isolation(self) -> None:
        session = self.open(SyntheticVendor(self))
        first = session.current_decision
        second = session.current_decision
        expected = {
            "pair_features": (1, 4, 32, 6), "candidate_features": (1, 32, 4),
            "candidate_slot_mask": (1, 32), "candidate_valid_mask": (1, 4, 32),
            "map_features": (1, 4, 128, 128), "scalars": (1, 4, 3),
            "robot_type": (1, 4, 2), "scan": (1, 4, 16),
        }
        for name, shape in expected.items():
            self.assertEqual(tuple(getattr(first.snapshot, name).shape), shape)
            self.assertNotEqual(
                getattr(first.snapshot, name).untyped_storage().data_ptr(),
                getattr(second.snapshot, name).untyped_storage().data_ptr(),
            )
        first.snapshot.candidate_valid_mask.fill_(True)
        self.assertFalse(bool(second.snapshot.candidate_valid_mask[0, 0, 0]))
        session.close()

    def test_public_mutation_cannot_change_internal_action_validation(self) -> None:
        fixture = SyntheticVendor(self)
        session = self.open(fixture)
        public = session.current_decision
        public.snapshot.candidate_valid_mask[0, 0, 0] = True
        actions = torch.tensor([[0, 32, 32, 32]], dtype=torch.int64)
        decoded = DecodedExternalActions(actions, actions == 32)
        with self.assertRaises(VendorActionValidationError):
            session.step(decision_id=0, decoded_actions=decoded)
        self.assertEqual(session.current_decision.decision_id, 0)
        self.assertEqual(fixture.probe.state["step_count"], 0)
        session.close()

    def test_decision_id_rejections_and_successful_increment(self) -> None:
        fixture = SyntheticVendor(self)
        session = self.open(fixture)
        for bad in (-1, 0.5, True, 1):
            with self.subTest(bad=bad):
                with self.assertRaises(VendorSessionStateError):
                    session.step(decision_id=bad, decoded_actions=fixture.all_idle())
        result = session.step(decision_id=0, decoded_actions=fixture.all_idle())
        self.assertEqual(result.consumed_decision_id, 0)
        self.assertEqual(result.next_decision.decision_id, 1)
        self.assertEqual(session.current_decision.decision_id, 1)
        with self.assertRaises(VendorSessionStateError):
            session.step(decision_id=0, decoded_actions=fixture.all_idle())
        session.close()

    def test_input_validation_failure_does_not_consume_decision(self) -> None:
        fixture = SyntheticVendor(self)
        session = self.open(fixture)
        with self.assertRaises(VendorActionValidationError):
            session.step(decision_id=0, decoded_actions=object())
        self.assertEqual(session.current_decision.decision_id, 0)
        self.assertEqual(fixture.probe.state["step_count"], 0)
        session.close()


class DecodedActionValidationTests(SessionTestCase):
    def test_type_rank_shape_dtype_and_idle_mask_contracts(self) -> None:
        fixture = SyntheticVendor(self)
        cases = [
            object(),
            DecodedExternalActions(torch.full((4,), 32, dtype=torch.int64), torch.ones(4, dtype=torch.bool)),
            DecodedExternalActions(torch.full((1, 3), 32, dtype=torch.int64), torch.ones((1, 3), dtype=torch.bool)),
            DecodedExternalActions(torch.full((1, 4), 32, dtype=torch.int32), torch.ones((1, 4), dtype=torch.bool)),
            DecodedExternalActions(torch.full((1, 4), 32, dtype=torch.int64), torch.ones((1, 3), dtype=torch.bool)),
            DecodedExternalActions(torch.full((1, 4), 32, dtype=torch.int64), torch.ones((1, 4))),
        ]
        for case in cases:
            with self.subTest(case=type(case).__name__):
                session = self.open(fixture)
                with self.assertRaises(VendorActionValidationError):
                    session.step(decision_id=0, decoded_actions=case)
                self.assertEqual(session.current_decision.decision_id, 0)
                session.close()

    def test_range_idle_feasibility_and_real_uniqueness_rejections(self) -> None:
        fixture = SyntheticVendor(self)
        action_cases = (
            ([-1, 32, 32, 32], None),
            ([33, 32, 32, 32], None),
            ([32, 32, 32, 32], [False, True, True, True]),
            ([0, 32, 32, 32], None),
            ([1, 1, 32, 32], None),
        )
        for values, idle_values in action_cases:
            with self.subTest(values=values):
                session = self.open(fixture)
                actions = torch.tensor([values], dtype=torch.int64)
                idle = actions == 32 if idle_values is None else torch.tensor([idle_values])
                with self.assertRaises(VendorActionValidationError):
                    session.step(
                        decision_id=0,
                        decoded_actions=DecodedExternalActions(actions, idle),
                    )
                self.assertEqual(fixture.probe.state["step_count"], 0)
                session.close()

    def test_repeated_idle_all_idle_and_mixed_unique_actions_are_accepted(self) -> None:
        fixture = SyntheticVendor(self)
        for values in ([32, 32, 32, 32], [1, 2, 32, 3]):
            with self.subTest(values=values):
                session = self.open(fixture)
                actions = torch.tensor([values], dtype=torch.int64)
                result = session.step(
                    decision_id=0,
                    decoded_actions=DecodedExternalActions(actions, actions == 32),
                )
                self.assertEqual(result.next_decision.decision_id, 1)
                session.close()

    def test_vendor_action_mutation_cannot_change_caller_actions(self) -> None:
        fixture = SyntheticVendor(self)
        fixture.probe.state["mutate_received_actions"] = True
        session = self.open(fixture)
        decoded = fixture.all_idle()
        before = decoded.actions.clone()
        session.step(decision_id=0, decoded_actions=decoded)
        self.assertTrue(torch.equal(decoded.actions, before))
        self.assertTrue(
            torch.equal(
                fixture.probe.state["received_actions_before_mutation"],
                before,
            )
        )
        session.close()

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_action_device_mismatch_is_rejected(self) -> None:
        fixture = SyntheticVendor(self)
        session = self.open(fixture, device="cpu")
        actions = torch.full((1, 4), 32, dtype=torch.int64, device="cuda:0")
        with self.assertRaises(VendorActionValidationError):
            session.step(
                decision_id=0,
                decoded_actions=DecodedExternalActions(actions, actions == 32),
            )
        session.close()


class StepResultContractTests(SessionTestCase):
    def test_valid_step_contract_storage_and_no_extra_lifecycle_calls(self) -> None:
        fixture = SyntheticVendor(self)
        session = self.open(fixture)
        result = session.step(decision_id=0, decoded_actions=fixture.all_idle())
        self.assertEqual(fixture.probe.state["step_count"], 1)
        self.assertEqual(fixture.probe.state["project_get_obs_count"], 1)
        self.assertEqual(fixture.probe.state["explicit_reset_count"], 0)
        self.assertEqual(fixture.probe.state["commit_count"], 0)
        self.assertEqual(fixture.probe.state["tentative_count"], 0)
        self.assertEqual(tuple(result.reward.shape), (1, 4))
        self.assertEqual(tuple(result.terminated.shape), (1,))
        self.assertEqual(tuple(result.truncated.shape), (1,))
        self.assertFalse(bool(result.auto_reset_mask.any()))
        external = fixture.probe.state["external_return"]
        self.assertNotEqual(result.reward.untyped_storage().data_ptr(), external["reward"].untyped_storage().data_ptr())
        self.assertNotEqual(result.terminated.untyped_storage().data_ptr(), external["terminated"].untyped_storage().data_ptr())
        self.assertNotEqual(result.metrics.distance.untyped_storage().data_ptr(), external["info"]["dist"].untyped_storage().data_ptr())
        next_current = session.current_decision
        self.assertNotEqual(
            result.next_decision.snapshot.pair_features.untyped_storage().data_ptr(),
            next_current.snapshot.pair_features.untyped_storage().data_ptr(),
        )
        result.next_decision.snapshot.scalars.fill_(1)
        self.assertFalse(bool((session.current_decision.snapshot.scalars == 1).all()))
        session.close()

    def test_done_transition_preserves_metrics_and_post_reset_next_snapshot(self) -> None:
        fixture = SyntheticVendor(self)
        fixture.probe.state["mode"] = "done"
        session = self.open(fixture)
        result = session.step(decision_id=0, decoded_actions=fixture.all_idle())
        self.assertAlmostEqual(result.metrics.coverage.item(), 0.95)
        self.assertEqual(result.metrics.delta_area.tolist(), [1.5])
        self.assertEqual(result.terminated.tolist(), [True])
        self.assertEqual(result.truncated.tolist(), [False])
        self.assertEqual(result.auto_reset_mask.tolist(), [True])
        self.assertTrue(
            bool((result.next_decision.snapshot.candidate_features[..., 0] == 0.75).all())
        )
        session.close()

    def test_missing_extra_info_and_bad_return_length_close_session(self) -> None:
        for mode in ("missing_info", "extra_info", "bad_return_length"):
            with self.subTest(mode=mode):
                fixture = SyntheticVendor(self)
                fixture.probe.state["mode"] = mode
                session = self.open(fixture)
                with self.assertRaises(VendorStepSchemaError):
                    session.step(decision_id=0, decoded_actions=fixture.all_idle())
                self.assertEqual(_vendor_modules(), [])
                with self.assertRaises(VendorSessionStateError):
                    _ = session.current_decision

    def test_reward_done_and_each_info_field_contract_are_validated(self) -> None:
        modes = (
            "reward_shape", "reward_dtype", "reward_nonfinite",
            "terminated_shape", "terminated_dtype", "truncated_shape", "truncated_dtype",
            "coverage_shape", "coverage_dtype", "coverage_nonfinite", "coverage_range",
            "delta_shape", "delta_dtype", "delta_nonfinite", "delta_negative",
            "dist_shape", "dist_dtype", "dist_nonfinite", "dist_negative",
            "collided_shape", "collided_dtype", "frontiers_shape", "frontiers_dtype",
        )
        for mode in modes:
            with self.subTest(mode=mode):
                fixture = SyntheticVendor(self)
                fixture.probe.state["mode"] = mode
                session = self.open(fixture)
                with self.assertRaises(VendorStepSchemaError):
                    session.step(decision_id=0, decoded_actions=fixture.all_idle())
                self.assertEqual(_vendor_modules(), [])

    def test_observation_projection_failure_closes_session(self) -> None:
        fixture = SyntheticVendor(self)
        fixture.probe.state["mode"] = "observation_bad"
        session = self.open(fixture)
        with self.assertRaisesRegex(VendorStepSchemaError, "TASK-006"):
            session.step(decision_id=0, decoded_actions=fixture.all_idle())
        self.assertEqual(_vendor_modules(), [])

    def test_external_step_exception_closes_session(self) -> None:
        fixture = SyntheticVendor(self)
        fixture.probe.state["mode"] = "step_exception"
        session = self.open(fixture)
        with self.assertRaises(VendorStepExecutionError):
            session.step(decision_id=0, decoded_actions=fixture.all_idle())
        self.assertEqual(_vendor_modules(), [])
        with self.assertRaises(VendorSessionStateError):
            session.step(decision_id=0, decoded_actions=fixture.all_idle())

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_step_output_device_mismatch_closes_cuda_session(self) -> None:
        fixture = SyntheticVendor(self)
        fixture.probe.state["mode"] = "reward_cpu"
        session = self.open(fixture, device="cuda:0")
        with self.assertRaises(VendorStepSchemaError):
            session.step(decision_id=0, decoded_actions=fixture.all_idle(device="cuda:0"))
        self.assertEqual(_vendor_modules(), [])


class CleanupAndDeviceTests(SessionTestCase):
    def test_close_restores_config_modules_process_state_and_is_idempotent(self) -> None:
        fixture = SyntheticVendor(self)
        config = fixture.config()
        before_path = list(sys.path)
        before_present = "MARL_BASE" in os.environ
        before_value = os.environ.get("MARL_BASE")
        before_bytecode = sys.dont_write_bytecode
        session = open_session(config)
        config_ref = fixture.probe.state["config_ref"]
        original_cache = fixture.package_root.parent / "vendor-default-cache"
        session.close()
        session.close()
        self.assertEqual(_vendor_modules(), [])
        self.assertEqual(sys.path, before_path)
        self.assertEqual("MARL_BASE" in os.environ, before_present)
        self.assertEqual(os.environ.get("MARL_BASE"), before_value)
        self.assertEqual(sys.dont_write_bytecode, before_bytecode)
        self.assertEqual(Path(config_ref.CACHE_DIR), original_cache)
        with self.assertRaises(VendorSessionStateError):
            _ = session.current_decision
        with self.assertRaises(VendorSessionStateError):
            session.step(decision_id=0, decoded_actions=fixture.all_idle())

    def test_cpu_session_step_outputs_stay_on_cpu(self) -> None:
        fixture = SyntheticVendor(self)
        with self.open(fixture, device="cpu") as session:
            result = session.step(decision_id=0, decoded_actions=fixture.all_idle())
            tensors = (
                result.reward, result.terminated, result.truncated,
                result.auto_reset_mask, result.metrics.coverage,
                result.metrics.distance, result.next_decision.snapshot.pair_features,
            )
            self.assertTrue(all(t.device.type == "cpu" for t in tensors))

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_session_action_step_and_results_stay_on_cuda(self) -> None:
        fixture = SyntheticVendor(self)
        with self.open(fixture, device="cuda:0") as session:
            result = session.step(
                decision_id=0,
                decoded_actions=fixture.all_idle(device="cuda:0"),
            )
            tensors = (
                result.reward, result.terminated, result.truncated,
                result.auto_reset_mask, result.metrics.coverage,
                result.metrics.distance, result.next_decision.snapshot.pair_features,
            )
            self.assertTrue(all(t.device.type == "cuda" for t in tensors))


class StaticProhibitionTests(unittest.TestCase):
    def test_runtime_has_only_allowed_vendor_lifecycle_calls(self) -> None:
        tree = ast.parse((ADAPTER_DIR / "runtime_session.py").read_text(encoding="utf-8"))
        attributes = [
            node.func.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        ]
        self.assertEqual(attributes.count("step"), 1)
        self.assertEqual(attributes.count("get_obs"), 1)
        for forbidden in ("reset", "commit_one", "apply_tentative", "_refresh_candidates"):
            self.assertNotIn(forbidden, attributes)

    def test_runtime_has_no_matching_policy_training_or_output_calls(self) -> None:
        source = (ADAPTER_DIR / "runtime_session.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        names = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    names.append(node.func.id.lower())
                elif isinstance(node.func, ast.Attribute):
                    names.append(node.func.attr.lower())
        forbidden = {
            "assemble_matching_problem", "solve_exact_max_weight_matching",
            "decode_matching_columns", "train", "evaluate", "save", "savefig",
            "write_text", "write_bytes", "popen", "run", "check_call", "check_output",
        }
        self.assertEqual(sorted(set(names) & forbidden), [])

    def test_runtime_imports_no_forbidden_dependency(self) -> None:
        tree = ast.parse((ADAPTER_DIR / "runtime_session.py").read_text(encoding="utf-8"))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name.lower() for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append((node.module or "").lower())
        for forbidden in ("marl_explore", "env_skrl", "skrl", "isaaclab", "isaacsim", "scipy", "numpy", "subprocess"):
            self.assertFalse(any(forbidden in name for name in imports), forbidden)


if __name__ == "__main__":
    unittest.main()
