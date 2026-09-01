"""ENVOY E1 tests: {UNK,FREE,OCC} belief with monotone first-reveal and >=2-hit thresholding (V-12).

Loaded by absolute path via importlib + a fake namespace package (cwd-independent). Only ``torch`` is
imported; Isaac is never touched.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest

import torch


PROJECT = Path(__file__).resolve().parents[2] / "isaac_marl"
ROOT = "a3d_belief_test_pkg"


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
_namespace(f"{ROOT}.active3d.perception", PROJECT / "active3d" / "perception")
shared_spec = _load(f"{ROOT}.shared_spec", PROJECT / "shared_spec.py")
raymarch = _load(
    f"{ROOT}.active3d.perception.raymarch", PROJECT / "active3d" / "perception" / "raymarch.py"
)
belief_mod = _load(
    f"{ROOT}.active3d.perception.belief", PROJECT / "active3d" / "perception" / "belief.py"
)

BeliefState = belief_mod.BeliefState
UNK, FREE, OCC = belief_mod.UNK, belief_mod.FREE, belief_mod.OCC


def _scan(free, occ, batch=1, robots=4):
    h, w = free.shape[-2], free.shape[-1]
    return raymarch.ScanResult(
        free_obs=free, occ_obs=occ, sector_scan=torch.ones(batch, robots, raymarch.SCAN_SECTORS)
    )


def _zeros(b=1, l=1, h=8, w=8):
    return torch.zeros(b, l, h, w)


class RevealThresholdTests(unittest.TestCase):
    def test_reveal_requires_two_hits(self):
        bel = BeliefState(1, 1, 8, 8)
        free = _zeros()
        free[0, 0, 5, 5] = 1.0
        newly = bel.update(_scan(free, _zeros()))
        self.assertFalse(bool(bel.known[0, 0, 5, 5]))  # 1 hit -> not revealed
        self.assertEqual(int(newly.sum()), 0)

        newly2 = bel.update(_scan(free, _zeros()))  # second corroborating hit
        self.assertTrue(bool(bel.known[0, 0, 5, 5]))
        self.assertTrue(bool(bel.free_mask[0, 0, 5, 5]))
        self.assertEqual(int(bel.belief()[0, 0, 5, 5]), FREE)
        self.assertTrue(bool(newly2[0, 0, 5, 5]))  # revealed exactly on this update

    def test_two_beams_one_scan_reveal(self):
        bel = BeliefState(1, 1, 8, 8)
        free = _zeros()
        free[0, 0, 2, 2] = 2.0  # two rays in a single scan
        bel.update(_scan(free, _zeros()))
        self.assertTrue(bool(bel.known[0, 0, 2, 2]))


class OccPriorityTests(unittest.TestCase):
    def test_occ_beats_free(self):
        bel = BeliefState(1, 1, 8, 8)
        free = _zeros()
        occ = _zeros()
        free[0, 0, 3, 3] = 3.0
        occ[0, 0, 3, 3] = 2.0
        bel.update(_scan(free, occ))
        self.assertTrue(bool(bel.occ_mask[0, 0, 3, 3]))
        self.assertFalse(bool(bel.free_mask[0, 0, 3, 3]))
        self.assertEqual(int(bel.belief()[0, 0, 3, 3]), OCC)

    def test_belief_values_are_in_domain(self):
        bel = BeliefState(1, 1, 8, 8)
        free = _zeros()
        occ = _zeros()
        free[0, 0, 1, 1] = 2.0
        occ[0, 0, 6, 6] = 2.0
        bel.update(_scan(free, occ))
        vals = set(int(v) for v in bel.belief().unique().tolist())
        self.assertTrue(vals.issubset({UNK, FREE, OCC}))


class MonotoneTests(unittest.TestCase):
    def test_known_never_unreveals(self):
        bel = BeliefState(1, 1, 8, 8)
        free = _zeros()
        free[0, 0, 4, 4] = 2.0
        bel.update(_scan(free, _zeros()))
        self.assertTrue(bool(bel.known[0, 0, 4, 4]))
        # a subsequent empty scan must not un-reveal
        newly = bel.update(_scan(_zeros(), _zeros()))
        self.assertTrue(bool(bel.known[0, 0, 4, 4]))
        self.assertEqual(int(newly.sum()), 0)

    def test_free_can_become_occ_but_stays_known(self):
        bel = BeliefState(1, 1, 8, 8)
        free = _zeros()
        free[0, 0, 4, 4] = 2.0
        bel.update(_scan(free, _zeros()))
        self.assertEqual(int(bel.belief()[0, 0, 4, 4]), FREE)
        occ = _zeros()
        occ[0, 0, 4, 4] = 2.0
        bel.update(_scan(_zeros(), occ))
        self.assertEqual(int(bel.belief()[0, 0, 4, 4]), OCC)  # refined to OCC
        self.assertTrue(bool(bel.known[0, 0, 4, 4]))          # but first-reveal is monotone

    def test_counts_summaries(self):
        bel = BeliefState(2, 1, 8, 8)
        free = torch.zeros(2, 1, 8, 8)
        free[:, 0, 0, 0] = 2.0
        free[:, 0, 0, 1] = 2.0
        bel.update(_scan(free, torch.zeros(2, 1, 8, 8), batch=2))
        self.assertTrue(torch.equal(bel.free_count(), torch.tensor([2, 2])))
        self.assertTrue(torch.equal(bel.known_count(), torch.tensor([2, 2])))


class IntegrationV12Tests(unittest.TestCase):
    """sense() + BeliefState together must not leak free behind walls or over floor holes."""

    def _world(self, h=48, w=48, cell=0.2):
        solid = torch.zeros(1, 1, h, w, dtype=torch.bool)
        floor = torch.ones(1, 1, h, w, dtype=torch.bool)
        return raymarch.WorldGeometry(solid=solid, floor_support=floor, origin=(0.0, 0.0), cell_size=cell)

    def _robot(self, col, row, cell=0.2):
        x = (col + 0.5) * cell
        y = (row + 0.5) * cell
        return torch.tensor([[[x, y]]], dtype=torch.float32), torch.zeros(1, 1)

    def test_wall_occludes_belief(self):
        world = self._world()
        world.solid[0, 0, :, 24] = True
        pos, yaw = self._robot(12, 24)
        bel = BeliefState.for_world(world)
        for _ in range(2):  # two scans so single-beam cells cross the reveal threshold
            bel.update(raymarch.sense(world, pos, yaw, [shared_spec.TYPE_LOCOBOT]))
        belief = bel.belief()
        # nothing behind the wall is revealed at all
        self.assertEqual(int(bel.known[0, 0, :, 25:].sum()), 0)
        # some wall cells are OCC, some front cells are FREE
        self.assertGreater(int((belief[0, 0, :, 24] == OCC).sum()), 0)
        self.assertGreater(int((belief[0, 0, 24, 13:24] == FREE).sum()), 0)

    def test_atrium_hole_stays_unknown(self):
        world = self._world()
        world.floor_support[0, 0, :, 20:25] = False  # unsupported strip
        pos, yaw = self._robot(12, 24)
        bel = BeliefState.for_world(world)
        for _ in range(2):
            bel.update(raymarch.sense(world, pos, yaw, [shared_spec.TYPE_LOCOBOT]))
        # the unsupported strip never becomes known/free
        self.assertEqual(int(bel.known[0, 0, :, 20:25].sum()), 0)
        self.assertEqual(int((bel.belief()[0, 0, :, 20:25] == FREE).sum()), 0)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
