"""OWNER: PILOT — tests for the P1 revenue-heuristic baseline (contract C1).

Modules are loaded by absolute path under a private namespace root (the repo's standard pattern) so
the tests do not depend on an editable install or the current working directory, and never import the
heavy top-level ``isaac_marl`` package. Only ``torch`` is imported; Isaac is never touched.

Verified properties:
- projection correctness (C1 pair/cand front slice feeds the reused heuristic unchanged);
- feasibility: every decision yields injective, in-range ``[0, K]`` actions with 0 invalid selections;
- determinism: identical snapshot => byte-identical actions (stateless, no RNG);
- both strategies (greedy_sequential / exact) produce contract-valid actions;
- callable convention: ``policy(snapshot) -> (B, R) int64`` on the snapshot device.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest

import torch


PROJECT = Path(__file__).resolve().parents[2] / "isaac_marl"
ROOT = "a3d_policy_baseline_test_pkg"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_namespace(ROOT, PROJECT)
_namespace(f"{ROOT}.active3d", PROJECT / "active3d")
_namespace(f"{ROOT}.goal_assignment", PROJECT / "goal_assignment")
_namespace(f"{ROOT}.active3d.policies", PROJECT / "active3d" / "policies")
_namespace(f"{ROOT}.active3d.policies.baseline", PROJECT / "active3d" / "policies" / "baseline")

contracts = _load(f"{ROOT}.active3d.contracts", PROJECT / "active3d" / "contracts.py")
synthetic = _load(f"{ROOT}.active3d.synthetic", PROJECT / "active3d" / "synthetic.py")
for _short in ("heuristic_utility", "matching_problem", "exact_matching", "greedy_sequential"):
    _load(f"{ROOT}.goal_assignment.{_short}", PROJECT / "goal_assignment" / f"{_short}.py")
policy_mod = _load(
    f"{ROOT}.active3d.policies.baseline.policy",
    PROJECT / "active3d" / "policies" / "baseline" / "policy.py",
)

heuristic_utility = sys.modules[f"{ROOT}.goal_assignment.heuristic_utility"]
matching_problem = sys.modules[f"{ROOT}.goal_assignment.matching_problem"]

HeuristicBaselineConfig = policy_mod.HeuristicBaselineConfig
HeuristicBaselinePolicy = policy_mod.HeuristicBaselinePolicy
HeuristicBaselineError = policy_mod.HeuristicBaselineError
K = contracts.K
IDLE = contracts.IDLE_ACTION


def _snap(batch=2, layers=1, seed=0, dtype=torch.float32):
    return synthetic.make_synthetic_snapshot(batch=batch, layers=layers, seed=seed, dtype=dtype)


class ConfigTests(unittest.TestCase):
    def test_default_is_greedy(self):
        self.assertEqual(HeuristicBaselineConfig().strategy, "greedy_sequential")

    def test_unknown_strategy_rejected(self):
        with self.assertRaises(HeuristicBaselineError):
            HeuristicBaselineConfig(strategy="rrt_star")

    def test_bad_robot_order_rejected(self):
        with self.assertRaises(HeuristicBaselineError):
            HeuristicBaselineConfig(robot_order=(0, 1, "x"))  # type: ignore[arg-type]


class ActionContractTests(unittest.TestCase):
    def _check_actions(self, snap, actions):
        self.assertEqual(tuple(actions.shape), (snap.batch_size, snap.robot_count))
        self.assertEqual(actions.dtype, torch.int64)
        self.assertEqual(actions.device, snap.device)
        self.assertTrue(bool((actions >= 0).all()))
        self.assertTrue(bool((actions <= IDLE).all()))

    def test_greedy_actions_valid(self):
        snap = _snap(seed=1)
        policy = HeuristicBaselinePolicy(HeuristicBaselineConfig(strategy="greedy_sequential"))
        actions = policy(snap)
        self._check_actions(snap, actions)

    def test_exact_actions_valid(self):
        snap = _snap(seed=2)
        policy = HeuristicBaselinePolicy(HeuristicBaselineConfig(strategy="exact"))
        actions = policy(snap)
        self._check_actions(snap, actions)

    def test_no_invalid_selection_and_injective_real_actions(self):
        for strategy in ("greedy_sequential", "exact"):
            with self.subTest(strategy=strategy):
                policy = HeuristicBaselinePolicy(HeuristicBaselineConfig(strategy=strategy))
                for seed in range(6):
                    snap = _snap(batch=2, seed=seed)
                    decision = policy.decide(snap)
                    # invalid selection count is 0 by construction
                    self.assertEqual(decision.invalid_selection_count, 0)
                    # every selected candidate edge must be a valid edge
                    actions = decision.external_actions
                    non_idle = ~decision.idle_mask
                    for b in range(snap.batch_size):
                        for r in range(snap.robot_count):
                            if bool(non_idle[b, r]):
                                col = int(actions[b, r])
                                self.assertLess(col, K)
                                self.assertTrue(bool(snap.candidate_valid_mask[b, r, col]))
                    # real (non-IDLE) actions injective within an env
                    for b in range(snap.batch_size):
                        real = actions[b][non_idle[b]]
                        self.assertEqual(real.numel(), torch.unique(real).numel())


class DeterminismTests(unittest.TestCase):
    def test_same_snapshot_bitwise_identical(self):
        for strategy in ("greedy_sequential", "exact"):
            with self.subTest(strategy=strategy):
                policy = HeuristicBaselinePolicy(HeuristicBaselineConfig(strategy=strategy))
                snap_a = _snap(seed=7)
                snap_b = _snap(seed=7)
                self.assertTrue(torch.equal(policy(snap_a), policy(snap_b)))

    def test_float64_snapshot_supported(self):
        policy = HeuristicBaselinePolicy(HeuristicBaselineConfig(strategy="exact"))
        snap = _snap(seed=3, dtype=torch.float64)
        actions = policy(snap)
        self.assertEqual(actions.dtype, torch.int64)


class ProjectionTests(unittest.TestCase):
    def test_matches_direct_reuse_pipeline(self):
        """The policy's utilities equal a direct call to the reused heuristic on the front slice."""

        snap = _snap(batch=2, seed=5)
        policy = HeuristicBaselinePolicy(HeuristicBaselineConfig(strategy="greedy_sequential"))
        decision = policy.decide(snap)

        pair6 = snap.pair_features[..., :6].clone()
        pair6[..., heuristic_utility.PATH_COST_INDEX].clamp_(0.0, 1.0)
        cand4 = snap.candidate_features[..., :4]
        expected = heuristic_utility.compute_revenue_heuristic_utilities(
            pair6, cand4, config=heuristic_utility.RevenueHeuristicConfig(3.0, 1.0, 0.0)
        )
        self.assertTrue(
            torch.equal(decision.candidate_utilities, expected.candidate_utilities)
        )
        self.assertTrue(torch.equal(decision.idle_utilities, expected.idle_utilities))

    def test_selected_columns_decode_consistently(self):
        """Decoding the policy's matching columns reproduces its external actions."""

        snap = _snap(batch=2, seed=8)
        policy = HeuristicBaselinePolicy(HeuristicBaselineConfig(strategy="exact"))
        decision = policy.decide(snap)
        problem = matching_problem.assemble_matching_problem(
            decision.candidate_utilities, decision.idle_utilities, snap.candidate_valid_mask
        )
        decoded = matching_problem.decode_matching_columns(
            problem, decision.selected_matching_columns
        )
        self.assertTrue(torch.equal(decoded.actions, decision.external_actions))


class AllInvalidResolvesToIdleTests(unittest.TestCase):
    def test_robot_with_no_valid_candidate_takes_idle(self):
        """A robot whose candidate columns are all invalid must resolve to IDLE (action K)."""

        snap = _snap(batch=1, seed=4)
        # force robot 0 to have no valid candidate
        valid = snap.candidate_valid_mask.clone()
        valid[:, 0, :] = False
        import dataclasses

        forced = dataclasses.replace(snap, candidate_valid_mask=valid)
        for strategy in ("greedy_sequential", "exact"):
            with self.subTest(strategy=strategy):
                policy = HeuristicBaselinePolicy(HeuristicBaselineConfig(strategy=strategy))
                decision = policy.decide(forced)
                self.assertEqual(int(decision.external_actions[0, 0]), IDLE)
                self.assertTrue(bool(decision.idle_mask[0, 0]))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
