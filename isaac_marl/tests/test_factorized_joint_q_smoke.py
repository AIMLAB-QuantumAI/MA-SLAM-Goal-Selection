"""Bounded synthetic contract tests for TASK-018 smoke-training primitives."""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError, replace
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest

import torch


PROJECT = Path(__file__).resolve().parents[1] / "isaac_marl"
REPOSITORY = Path(__file__).resolve().parents[2]
ROOT = "task018_smoke"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name); module.__path__ = [str(path)]; module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_namespace(ROOT, PROJECT)
for package in ("goal_assignment", "integrations", "learning", "training"):
    _namespace(f"{ROOT}.{package}", PROJECT / package)
_namespace(f"{ROOT}.integrations.rrt_marl_vendor", PROJECT / "integrations" / "rrt_marl_vendor")
X = _load(f"{ROOT}.goal_assignment.exact_matching", PROJECT / "goal_assignment" / "exact_matching.py")
M = _load(f"{ROOT}.goal_assignment.matching_problem", PROJECT / "goal_assignment" / "matching_problem.py")
S = _load(f"{ROOT}.integrations.rrt_marl_vendor.observation_snapshot", PROJECT / "integrations" / "rrt_marl_vendor" / "observation_snapshot.py")
F = _load(f"{ROOT}.learning.factorized_joint_q", PROJECT / "learning" / "factorized_joint_q.py")
J = _load(f"{ROOT}.learning.joint_q_learning", PROJECT / "learning" / "joint_q_learning.py")
T = _load(f"{ROOT}.training.factorized_joint_q_smoke", PROJECT / "training" / "factorized_joint_q_smoke.py")


def snapshot(batch: int = 1, robots: int = 4, candidates: int = 32, device: str = "cpu") -> object:
    generator = torch.Generator().manual_seed(1800 + batch + robots + candidates)
    def rand(shape: tuple[int, ...]) -> torch.Tensor:
        return torch.rand(shape, generator=generator).to(device)
    slot = torch.ones((batch, candidates), dtype=torch.bool, device=device)
    valid = slot[:, None, :].expand(batch, robots, candidates).clone()
    robot_type = torch.zeros((batch, robots, 2), device=device); robot_type[..., 0] = 1
    robot_type[:, 1::2, 0] = 0; robot_type[:, 1::2, 1] = 1
    return S.CandidateDecisionSnapshot(
        pair_features=rand((batch, robots, candidates, 6)),
        candidate_features=rand((batch, candidates, 4)),
        candidate_slot_mask=slot, candidate_valid_mask=valid,
        map_features=rand((batch, 4, 128, 128)), scalars=rand((batch, robots, 3)),
        robot_type=robot_type, scan=rand((batch, robots, 16)),
    )


def clone(value: object) -> object:
    return S.CandidateDecisionSnapshot(**{name: getattr(value, name).clone() for name in T.SNAPSHOT_FIELDS})


def columns(value: object) -> torch.Tensor:
    return torch.arange(value.robot_count, dtype=torch.int64, device=value.device).unsqueeze(0).expand(value.batch_size, -1).clone()


def append_one(replay: object, value: object, scenario_id: str = "TR000") -> None:
    replay.append(value, columns(value), torch.ones((1, value.robot_count), device=value.device), clone(value), torch.zeros(1, dtype=torch.bool, device=value.device), torch.zeros(1, dtype=torch.bool, device=value.device), scenario_id=scenario_id)


def tiny_network(value: object) -> object:
    torch.manual_seed(18)
    return F.FactorizedJointQNetwork().to(value.device)


def tiny_sample() -> tuple[object, object, object, object, object]:
    value = snapshot(1, 2, 3)
    replay = T.FactorizedJointQReplayBuffer(capacity=8, robot_count=2, candidate_count=3)
    append_one(replay, value); append_one(replay, value)
    online = tiny_network(value); target = J.create_frozen_target_network(online)
    optimizer = torch.optim.Adam(online.parameters(), lr=1e-4)
    sample = replay.sample(batch_size=2, generator=torch.Generator().manual_seed(1), device="cpu")
    return value, online, target, optimizer, sample


class ConfigAndSelectionTests(unittest.TestCase):
    def test_public_error_hierarchy_and_frozen_config(self) -> None:
        for error in (T.FactorizedJointQSmokeConfigError, T.FactorizedJointQReplayError, T.FactorizedJointQUpdateError, T.FactorizedJointQCheckpointError, T.FactorizedJointQSmokeArtifactError):
            self.assertTrue(issubclass(error, T.FactorizedJointQSmokeError))
        config = T.FactorizedJointQSmokeConfig(); self.assertEqual((config.maximum_updates, config.expected_target_syncs), (48, 6))
        with self.assertRaises(FrozenInstanceError): config.gamma = 0.5

    def test_defaults_match_frozen_json(self) -> None:
        data = json.loads((REPOSITORY / "isaac_marl/configs/active_exploration/factorized_joint_q_smoke_v1.json").read_text(encoding="utf-8"))
        config = T.FactorizedJointQSmokeConfig()
        self.assertEqual(data["schema_version"], "factorized-joint-q-smoke-v1")
        self.assertEqual(data["smoke_id"], "FACTORIZED-JOINT-Q-SMOKE-V1")
        self.assertEqual(data["optimizer"]["maximum_updates"], config.maximum_updates)
        self.assertEqual(data["replay"]["capacity"], config.replay_capacity)
        self.assertEqual(data["target"]["hard_sync_interval_updates"], config.target_sync_interval)

    def test_invalid_optimizer_replay_and_schedule_config(self) -> None:
        for kwargs in ({"replay_capacity": 0}, {"replay_batch_size": 17, "replay_capacity": 16}, {"replay_warmup": 8}, {"maximum_updates": 47}, {"learning_rate": float("nan")}, {"epsilon_end": 1.1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(T.FactorizedJointQSmokeConfigError): T.FactorizedJointQSmokeConfig(**kwargs)

    def test_epsilon_start_mid_end_and_tail(self) -> None:
        config = T.FactorizedJointQSmokeConfig()
        self.assertEqual(T.linear_epsilon_schedule(0, config), 1.0)
        self.assertAlmostEqual(T.linear_epsilon_schedule(63, config), 0.2)
        self.assertAlmostEqual(T.linear_epsilon_schedule(100, config), 0.2)
        self.assertGreater(T.linear_epsilon_schedule(31, config), 0.2)

    def test_deterministic_v2_subset_and_schedule(self) -> None:
        data = json.loads((REPOSITORY / "isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v2.json").read_text(encoding="utf-8"))
        selected = T.select_smoke_scenarios(data)
        self.assertEqual([x["scenario_id"] for x in selected["training"]], ["TR000", "TR001", "TR080", "TR081", "TR160", "TR161"])
        self.assertEqual([x["scenario_id"] for x in selected["validation"]], ["VA000", "VA020", "VA040"])
        self.assertEqual(len(selected["schedule"]), 18)
        self.assertEqual([x["symbol"] for x in selected["schedule"][:6]], list(T.TRAINING_SYMBOLS))

    def test_non_v2_and_missing_stratum_rejected(self) -> None:
        with self.assertRaises(T.FactorizedJointQSmokeConfigError): T.select_smoke_scenarios({"split_id": "POHANG-SPAWN-EVAL-V1"})


class ReplayTests(unittest.TestCase):
    def test_cpu_storage_clone_detach_and_bidirectional_independence(self) -> None:
        value = snapshot(); value.pair_features.requires_grad_(True)
        replay = T.FactorizedJointQReplayBuffer(capacity=2); append_one(replay, value)
        stored = replay._records[0].transition
        before = stored.state.pair_features.clone(); value.pair_features.data.add_(3)
        self.assertTrue(torch.equal(stored.state.pair_features, before))
        source = value.pair_features.detach().clone(); stored.state.pair_features.add_(4)
        self.assertTrue(torch.equal(value.pair_features.detach(), source))
        self.assertEqual(stored.state.device.type, "cpu"); self.assertFalse(stored.state.pair_features.requires_grad)

    def test_fifo_capacity_and_metadata(self) -> None:
        value = snapshot(); replay = T.FactorizedJointQReplayBuffer(capacity=2)
        for scenario in ("A", "B", "C"): append_one(replay, value, scenario)
        self.assertEqual((len(replay), replay.append_count, replay.eviction_count), (2, 3, 1))
        self.assertEqual(replay.metadata()["scenario_distribution"], {"A": 1, "B": 1, "C": 1})

    def test_uniform_fixed_generator_without_replacement(self) -> None:
        value = snapshot(); replay = T.FactorizedJointQReplayBuffer(capacity=8)
        for index in range(6): append_one(replay, value, str(index))
        a = replay.sample(batch_size=4, generator=torch.Generator().manual_seed(7), device="cpu")
        b = replay.sample(batch_size=4, generator=torch.Generator().manual_seed(7), device="cpu")
        self.assertEqual(a.indices, b.indices); self.assertEqual(len(set(a.indices)), 4)
        self.assertEqual(a.fingerprint, b.fingerprint)

    def test_stacking_shapes_and_device_transfer(self) -> None:
        values = [snapshot(), snapshot()]
        stacked = T.stack_candidate_decision_snapshots(values)
        self.assertEqual(tuple(stacked.pair_features.shape), (2, 4, 32, 6))
        moved = T.move_candidate_decision_snapshot(stacked, "cpu")
        self.assertNotEqual(moved.pair_features.untyped_storage().data_ptr(), stacked.pair_features.untyped_storage().data_ptr())
        if torch.cuda.is_available():
            replay = T.FactorizedJointQReplayBuffer(capacity=2); append_one(replay, values[0])
            sampled = replay.sample(batch_size=1, generator=torch.Generator().manual_seed(4), device="cuda:0")
            self.assertEqual(sampled.batch.device.type, "cuda")

    def test_private_idle_preserved_and_invalid_columns_rejected(self) -> None:
        value = snapshot(); replay = T.FactorizedJointQReplayBuffer(capacity=2)
        idle = 32 + torch.arange(4).unsqueeze(0)
        replay.append(value, idle, torch.zeros((1, 4)), clone(value), torch.zeros(1, dtype=torch.bool), torch.zeros(1, dtype=torch.bool), scenario_id="I")
        sampled = replay.sample(batch_size=1, generator=torch.Generator().manual_seed(1), device="cpu")
        self.assertEqual(sampled.batch.selected_matching_columns.tolist(), idle.tolist())
        with self.assertRaises(T.FactorizedJointQReplayError):
            replay.append(value, torch.tensor([[0, 0, 2, 3]]), torch.zeros((1, 4)), clone(value), torch.zeros(1, dtype=torch.bool), torch.zeros(1, dtype=torch.bool), scenario_id="bad")
        counts = T.validate_selected_matching_columns(value, torch.tensor([[32, 32, 34, 35]]))
        self.assertGreater(counts["wrong_private_idle_count"], 0)


class UpdateAndCheckpointTests(unittest.TestCase):
    def test_one_update_changes_online_leaves_target_and_clips_finite(self) -> None:
        _, online, target, optimizer, sample = tiny_sample(); before = T.fingerprint_model_state(target)
        config = T.FactorizedJointQSmokeConfig(replay_capacity=8, replay_batch_size=2, replay_warmup=2, maximum_updates=2, target_sync_interval=2, expected_target_syncs=1, robot_count=2, candidate_count=3)
        result = T.perform_factorized_joint_q_optimizer_update(online, target, optimizer, sample, update_index=1, config=config)
        self.assertGreater(result.online_parameter_change_norm, 0); self.assertEqual(result.nan_inf_count, 0)
        self.assertLessEqual(result.post_clip_gradient_norm, 10.00001); self.assertEqual(T.fingerprint_model_state(target), before)
        self.assertFalse(result.target_sync_occurred)

    def test_hard_sync_only_at_scheduled_update(self) -> None:
        _, online, target, optimizer, sample = tiny_sample()
        config = T.FactorizedJointQSmokeConfig(replay_capacity=8, replay_batch_size=2, replay_warmup=2, maximum_updates=2, target_sync_interval=2, expected_target_syncs=1, robot_count=2, candidate_count=3)
        first = T.perform_factorized_joint_q_optimizer_update(online, target, optimizer, sample, update_index=1, config=config)
        second = T.perform_factorized_joint_q_optimizer_update(online, target, optimizer, sample, update_index=2, config=config)
        self.assertFalse(first.online_target_equal_after_sync); self.assertTrue(second.target_sync_occurred)
        self.assertTrue(second.online_target_equal_after_sync); self.assertFalse(target.training)
        self.assertTrue(all(not p.requires_grad for p in target.parameters()))
        self.assertEqual([index for index in range(1, 49) if index % 8 == 0], [8, 16, 24, 32, 40, 48])

    def _payload(self, online: object, target: object, optimizer: object, plan: str = "p") -> dict[str, object]:
        return {
            "schema_version": T.CHECKPOINT_SCHEMA, "task_id": "TASK-018", "experiment_id": "EXP-004",
            "model_id": "FACTORIZED-MATCHING-JOINT-Q-V1", "model_config": {"a": 1},
            "learning_config": {"gamma": 0.99}, "smoke_trainer_config": {"u": 48},
            "v2_split_provenance": {"file_sha256": "v2"}, "training_plan_sha256": plan,
            "online_state_dict": online.state_dict(), "target_state_dict": target.state_dict(),
            "optimizer_state_dict": optimizer.state_dict(), "environment_transition_count": 64,
            "optimizer_update_count": 48, "target_sync_count": 6, "replay_metadata": {},
            "seed_roles": {}, "scenario_schedule": [],
            "initial_online_parameter_fingerprint": "initial",
            "final_online_parameter_fingerprint": T.fingerprint_model_state(online),
            "target_parameter_fingerprint": T.fingerprint_model_state(target),
            "optimizer_state_fingerprint": T.fingerprint_optimizer_state(optimizer),
            "checkpoint_probe": {},
        }

    def test_atomic_checkpoint_strict_round_trip_and_wrong_contract_rejection(self) -> None:
        value = snapshot(); online = tiny_network(value); target = J.create_frozen_target_network(online)
        optimizer = torch.optim.Adam(online.parameters(), lr=1e-4)
        payload = self._payload(online, target, optimizer)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "checkpoint_final.pt"
            manifest = T.save_factorized_joint_q_checkpoint(path, payload)
            self.assertTrue(path.is_file()); self.assertGreater(manifest["bytes"], 0); self.assertFalse(Path(str(path) + ".tmp").exists())
            loaded_online = tiny_network(value); loaded_target = J.create_frozen_target_network(loaded_online)
            loaded_optimizer = torch.optim.Adam(loaded_online.parameters(), lr=1e-4)
            result = T.load_factorized_joint_q_checkpoint(path, loaded_online, loaded_target, loaded_optimizer, expected_model_config={"a": 1}, expected_learning_config={"gamma": 0.99}, expected_smoke_config={"u": 48}, expected_v2_file_sha256="v2", expected_training_plan_sha256="p")
            self.assertEqual(result.online_fingerprint, payload["final_online_parameter_fingerprint"])
            self.assertEqual(result.optimizer_fingerprint, payload["optimizer_state_fingerprint"])
            with self.assertRaises(T.FactorizedJointQCheckpointError):
                T.load_factorized_joint_q_checkpoint(path, loaded_online, loaded_target, loaded_optimizer, expected_model_config={"wrong": 1}, expected_learning_config={"gamma": 0.99}, expected_smoke_config={"u": 48}, expected_v2_file_sha256="v2", expected_training_plan_sha256="p")

    def test_probe_is_deterministic(self) -> None:
        value = snapshot(); network = tiny_network(value)
        self.assertEqual(T.build_checkpoint_probe(network), T.build_checkpoint_probe(network))


class _FakeSession:
    def __init__(self, initial: object, done_after: int = 3, fail: bool = False) -> None:
        self._snapshot = initial; self._decision_id = 0; self.done_after = done_after; self.fail = fail; self.closed = False
    @property
    def current_decision(self) -> object: return SimpleNamespace(decision_id=self._decision_id, snapshot=clone(self._snapshot))
    def __enter__(self) -> object: return self
    def __exit__(self, *args: object) -> bool: self.closed = True; return False
    def step(self, *, decision_id: int, decoded_actions: object) -> object:
        if self.fail: raise RuntimeError("fake failure")
        self._decision_id += 1; done = self._decision_id >= self.done_after
        next_decision = SimpleNamespace(decision_id=self._decision_id, snapshot=clone(self._snapshot))
        metrics = SimpleNamespace(coverage=torch.tensor([0.5]), delta_area=torch.tensor([0.1]), distance=torch.ones((1, self._snapshot.robot_count)), collided=torch.zeros((1, self._snapshot.robot_count), dtype=torch.bool), frontiers_exist=torch.ones(1, dtype=torch.bool))
        flag = torch.tensor([done])
        return SimpleNamespace(next_decision=next_decision, reward=torch.ones((1, self._snapshot.robot_count)), terminated=flag, truncated=torch.zeros(1, dtype=torch.bool), auto_reset_mask=flag, metrics=metrics)


class FakeSessionTests(unittest.TestCase):
    def test_loop_populates_replay_updates_and_stops_on_done(self) -> None:
        value = snapshot(1, 2, 3); fake = _FakeSession(value, done_after=3)
        replay = T.FactorizedJointQReplayBuffer(capacity=8, robot_count=2, candidate_count=3)
        online = tiny_network(value); target = J.create_frozen_target_network(online); optimizer = torch.optim.Adam(online.parameters(), lr=1e-4)
        config = T.FactorizedJointQSmokeConfig(replay_capacity=8, replay_batch_size=2, replay_warmup=2, maximum_updates=2, target_sync_interval=2, expected_target_syncs=1, collector_horizon=4, robot_count=2, candidate_count=3)
        scenario = {"scenario_id": "TRX", "scenario_sha256": "x", "stratum": "compact", "expected_initial_decision_fingerprint": T.fingerprint_candidate_decision_snapshot(value)}
        result = T.run_factorized_joint_q_smoke_episode(lambda: fake, online, target, optimizer, replay, torch.Generator().manual_seed(2), torch.Generator().manual_seed(3), scenario=scenario, cycle_index=0, episode_index=0, global_transition_offset=0, optimizer_update_offset=0, device="cpu", config=config)
        self.assertEqual((result.decisions, len(replay), len(result.updates)), (3, 3, 2)); self.assertTrue(result.environment_done); self.assertTrue(fake.closed)
        self.assertFalse(any(record["collector_horizon"] for record in result.transitions))

    def test_collector_horizon_does_not_fabricate_done_and_failure_cleans(self) -> None:
        value = snapshot(1, 2, 3); fake = _FakeSession(value, done_after=99)
        replay = T.FactorizedJointQReplayBuffer(capacity=8, robot_count=2, candidate_count=3)
        online = tiny_network(value); target = J.create_frozen_target_network(online); optimizer = torch.optim.Adam(online.parameters(), lr=1e-4)
        config = T.FactorizedJointQSmokeConfig(replay_capacity=8, replay_batch_size=2, replay_warmup=2, maximum_updates=2, target_sync_interval=2, expected_target_syncs=1, collector_horizon=2, robot_count=2, candidate_count=3)
        scenario = {"scenario_id": "TRX", "scenario_sha256": "x", "stratum": "compact", "expected_initial_decision_fingerprint": T.fingerprint_candidate_decision_snapshot(value)}
        result = T.run_factorized_joint_q_smoke_episode(lambda: fake, online, target, optimizer, replay, torch.Generator().manual_seed(2), torch.Generator().manual_seed(3), scenario=scenario, cycle_index=0, episode_index=0, global_transition_offset=0, optimizer_update_offset=0, device="cpu", config=config)
        self.assertTrue(result.collector_horizon); self.assertFalse(result.transitions[-1]["terminated"]); self.assertFalse(result.transitions[-1]["truncated"])
        broken = _FakeSession(value, fail=True)
        with self.assertRaises(RuntimeError):
            T.run_factorized_joint_q_smoke_episode(lambda: broken, online, target, optimizer, T.FactorizedJointQReplayBuffer(capacity=8, robot_count=2, candidate_count=3), torch.Generator().manual_seed(2), torch.Generator().manual_seed(3), scenario=scenario, cycle_index=0, episode_index=0, global_transition_offset=0, optimizer_update_offset=0, device="cpu", config=config)
        self.assertTrue(broken.closed)


class StaticAndArtifactTests(unittest.TestCase):
    def test_strict_json_and_jsonl_lines(self) -> None:
        with self.assertRaises(T.FactorizedJointQSmokeArtifactError): T.strict_json_dumps({"x": float("nan")})
        with self.assertRaises(T.FactorizedJointQSmokeArtifactError): T.strict_json_dumps({"tensor": torch.zeros(1)})
        lines = [T.strict_json_dumps({"i": i, "x": 1.0}) for i in range(3)]
        self.assertEqual([json.loads(line)["i"] for line in lines], [0, 1, 2])

    def test_no_vendor_subprocess_or_prohibited_algorithms(self) -> None:
        source_path = PROJECT / "training/factorized_joint_q_smoke.py"
        source = source_path.read_text(encoding="utf-8"); tree = ast.parse(source)
        imports = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        imports |= {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertFalse(any(name.startswith("marl_explore") or name.startswith("subprocess") for name in imports))
        lowered = source.lower()
        for forbidden in ("fixed_map_spawn_suite_v1", "assignment_strategy_spawn_suite", "prioritizedreplay", "smoothl1loss", "double_dqn", "mappo", "pairwise_q", "checkpoint_selection"):
            self.assertNotIn(forbidden, lowered)
        names = {node.id.lower() for node in ast.walk(tree) if isinstance(node, ast.Name)}
        self.assertNotIn("ppo", names)

    def test_tools_have_no_subprocess_or_direct_vendor_import_and_verifier_is_pure(self) -> None:
        tool_root = REPOSITORY / "isaac_marl/tools"
        for filename in ("run_factorized_joint_q_smoke_training.py", "evaluate_factorized_joint_q_smoke_checkpoint.py", "verify_factorized_joint_q_smoke.py"):
            tree = ast.parse((tool_root / filename).read_text(encoding="utf-8"))
            imports = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
            imports |= {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
            self.assertFalse(any(name.startswith("subprocess") or name.startswith("marl_explore") for name in imports))
            if filename.startswith("verify_"):
                self.assertFalse(any(name.startswith("torch") or "runtime_session" in name for name in imports))


if __name__ == "__main__":
    unittest.main()
