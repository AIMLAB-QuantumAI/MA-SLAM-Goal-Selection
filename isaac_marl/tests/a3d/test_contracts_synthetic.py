"""Contract tests: synthetic.py must satisfy contracts.py (C1-C3).

Modules are loaded by absolute path via ``importlib`` (the repo's standard pattern) so the tests do
not depend on an editable install or the current working directory. Only ``torch`` is imported;
Isaac is never touched.
"""

from __future__ import annotations

import dataclasses
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest

import torch


PROJECT = Path(__file__).resolve().parents[2] / "isaac_marl"
ROOT = "a3d_contract_test_pkg"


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
contracts = _load(f"{ROOT}.active3d.contracts", PROJECT / "active3d" / "contracts.py")
synthetic = _load(f"{ROOT}.active3d.synthetic", PROJECT / "active3d" / "synthetic.py")


class SnapshotValidityTests(unittest.TestCase):
    def test_valid_for_layers_1_and_2(self):
        for layers in (1, 2):
            with self.subTest(layers=layers):
                snap = synthetic.make_synthetic_snapshot(
                    batch=2, layers=layers, seed=layers, device="cpu"
                )
                # must not raise
                contracts.validate_decision3d_snapshot(snap, layers=layers)

    def test_shapes_and_dtypes(self):
        snap = synthetic.make_synthetic_snapshot(batch=3, layers=2, seed=5, device="cpu")
        self.assertEqual(tuple(snap.pair_features.shape), (3, contracts.R, contracts.K, 8))
        self.assertEqual(tuple(snap.candidate_features.shape), (3, contracts.K, 6))
        self.assertEqual(tuple(snap.candidate_slot_mask.shape), (3, contracts.K))
        self.assertEqual(tuple(snap.candidate_valid_mask.shape), (3, contracts.R, contracts.K))
        self.assertEqual(
            tuple(snap.map_features.shape),
            (3, contracts.MAP_CHANNELS_PER_LAYER * 2, contracts.H, contracts.W),
        )
        self.assertEqual(tuple(snap.scalars.shape), (3, contracts.R, contracts.SCALAR_DIM))
        self.assertEqual(snap.layer_count, 2)
        self.assertEqual(snap.candidate_slot_mask.dtype, torch.bool)
        self.assertEqual(snap.pair_features.dtype, torch.float32)

    def test_float64_dtype_is_accepted(self):
        snap = synthetic.make_synthetic_snapshot(
            batch=1, layers=1, seed=0, device="cpu", dtype=torch.float64
        )
        contracts.validate_decision3d_snapshot(snap, layers=1)

    def test_valid_mask_is_subset_of_slot_mask(self):
        snap = synthetic.make_synthetic_snapshot(batch=4, layers=1, seed=3, device="cpu")
        leak = snap.candidate_valid_mask & ~snap.candidate_slot_mask.unsqueeze(1)
        self.assertFalse(bool(leak.any()))


class DeterminismTests(unittest.TestCase):
    def test_same_seed_bitwise_identical(self):
        a = synthetic.make_synthetic_snapshot(batch=2, layers=1, seed=42, device="cpu")
        b = synthetic.make_synthetic_snapshot(batch=2, layers=1, seed=42, device="cpu")
        for field in a.__dataclass_fields__:
            with self.subTest(field=field):
                self.assertTrue(torch.equal(getattr(a, field), getattr(b, field)))

    def test_same_seed_identical_for_two_layers(self):
        a = synthetic.make_synthetic_snapshot(batch=2, layers=2, seed=9, device="cpu")
        b = synthetic.make_synthetic_snapshot(batch=2, layers=2, seed=9, device="cpu")
        for field in a.__dataclass_fields__:
            with self.subTest(field=field):
                self.assertTrue(torch.equal(getattr(a, field), getattr(b, field)))

    def test_different_seed_differs(self):
        a = synthetic.make_synthetic_snapshot(batch=2, layers=1, seed=1, device="cpu")
        b = synthetic.make_synthetic_snapshot(batch=2, layers=1, seed=2, device="cpu")
        self.assertFalse(torch.equal(a.pair_features, b.pair_features))


class InvariantViolationTests(unittest.TestCase):
    def _snap(self):
        return synthetic.make_synthetic_snapshot(batch=2, layers=1, seed=0, device="cpu")

    def test_subset_violation_raises(self):
        snap = self._snap()
        slot = snap.candidate_slot_mask.clone()
        cand = snap.candidate_features.clone()
        valid = snap.candidate_valid_mask.clone()
        # make the last slot a non-candidate (slot == real preserved) but mark it valid -> subset break
        slot[:, -1] = False
        cand[:, -1, 1] = 0.0
        valid[:, 0, -1] = True
        bad = dataclasses.replace(
            snap, candidate_slot_mask=slot, candidate_features=cand, candidate_valid_mask=valid
        )
        with self.assertRaises(contracts.ContractViolation):
            contracts.validate_decision3d_snapshot(bad, layers=1)

    def test_wrong_shape_raises(self):
        snap = self._snap()
        bad = dataclasses.replace(snap, scan=snap.scan[..., :8])  # (B,R,8) != (B,R,16)
        with self.assertRaises(contracts.ContractViolation):
            contracts.validate_decision3d_snapshot(bad, layers=1)

    def test_wrong_layers_raises(self):
        snap = synthetic.make_synthetic_snapshot(batch=2, layers=2, seed=0, device="cpu")
        with self.assertRaises(contracts.ContractViolation):
            contracts.validate_decision3d_snapshot(snap, layers=1)

    def test_non_finite_raises(self):
        snap = self._snap()
        bad_map = snap.map_features.clone()
        bad_map[0, 0, 0, 0] = float("nan")
        bad = dataclasses.replace(snap, map_features=bad_map)
        with self.assertRaises(contracts.ContractViolation):
            contracts.validate_decision3d_snapshot(bad, layers=1)

    def test_slot_must_equal_real_candidate(self):
        snap = self._snap()
        slot = snap.candidate_slot_mask.clone()
        slot[:, 0] = ~slot[:, 0]  # flip so slot != (real == 1)
        bad = dataclasses.replace(snap, candidate_slot_mask=slot)
        with self.assertRaises(contracts.ContractViolation):
            contracts.validate_decision3d_snapshot(bad, layers=1)


class StepResultTests(unittest.TestCase):
    def test_synthetic_step_result_is_valid(self):
        result = synthetic.make_synthetic_step_result(batch=2, seed=0, device="cpu")
        contracts.validate_step_result(result)

    def test_missing_metric_key_raises(self):
        result = synthetic.make_synthetic_step_result(batch=2, seed=0, device="cpu")
        metrics = dict(result.metrics)
        del metrics["coverage"]
        bad = dataclasses.replace(result, metrics=metrics)
        with self.assertRaises(contracts.ContractViolation):
            contracts.validate_step_result(bad)


class ExternalActionTests(unittest.TestCase):
    def test_shape_dtype_and_range(self):
        actions = synthetic.make_synthetic_external_actions(batch=5, seed=2, device="cpu")
        self.assertEqual(tuple(actions.shape), (5, contracts.R))
        self.assertEqual(actions.dtype, torch.int64)
        self.assertTrue(bool((actions >= 0).all()))
        self.assertTrue(bool((actions <= contracts.K).all()))  # K == IDLE is allowed


class CTDEObservationTests(unittest.TestCase):
    def test_synthetic_ctde_is_valid(self):
        ctde = synthetic.make_synthetic_ctde_observation(batch=2, seed=0, device="cpu")
        contracts.validate_ctde_observation(ctde)

    def test_ctde_cross_checks_against_snapshot(self):
        snap = synthetic.make_synthetic_snapshot(batch=2, layers=1, seed=1, device="cpu")
        ctde = synthetic.make_synthetic_ctde_observation(
            batch=2, seed=1, device="cpu", snapshot=snap
        )
        contracts.validate_ctde_observation(ctde, snap)

    def test_idle_column_must_be_true(self):
        ctde = synthetic.make_synthetic_ctde_observation(batch=2, seed=0, device="cpu")
        masks = dict(ctde.action_mask)
        first_key = sorted(masks)[0]
        broken = masks[first_key].clone()
        broken[:, contracts.K] = False  # IDLE no longer always feasible
        masks[first_key] = broken
        bad = dataclasses.replace(ctde, action_mask=masks)
        with self.assertRaises(contracts.ContractViolation):
            contracts.validate_ctde_observation(bad)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
