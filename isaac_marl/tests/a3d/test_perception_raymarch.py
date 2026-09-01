"""ENVOY E1 tests: vectorized LiDAR ray casting (V-12).

Loaded by absolute path via importlib + a fake namespace package, so the tests do not depend on an
editable install or the current working directory (mirrors ``test_contracts_synthetic.py``). Only
``torch`` is imported; Isaac is never touched.

V-12 targets exercised here: walls occlude (no free leak behind a wall); rays over a floor hole never
record FREE (floor-support gating); per-ray dedup (counts do not scale with march step size);
per-type beam specs come from ``shared_spec`` (not hardcoded).
"""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path
import sys
from types import ModuleType
import unittest

import torch


PROJECT = Path(__file__).resolve().parents[2] / "isaac_marl"  # inner package dir
ROOT = "a3d_raymarch_test_pkg"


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


def _empty_world(batch=1, layers=1, h=48, w=48, cell=0.2):
    solid = torch.zeros(batch, layers, h, w, dtype=torch.bool)
    floor = torch.ones(batch, layers, h, w, dtype=torch.bool)
    return raymarch.WorldGeometry(solid=solid, floor_support=floor, origin=(0.0, 0.0), cell_size=cell)


def _cell_center(col, row, cell=0.2, origin=(0.0, 0.0)):
    return (origin[0] + (col + 0.5) * cell, origin[1] + (row + 0.5) * cell)


class RaymarchShapeTests(unittest.TestCase):
    def test_full_fleet_shapes_and_scan_range(self):
        world = _empty_world(batch=2)
        r = shared_spec.R
        types = shared_spec.ROBOT_TYPE
        # place the fleet near the middle
        pos = torch.tensor([[_cell_center(24, 24)] * r] * 2, dtype=torch.float32)
        yaw = torch.zeros(2, r)
        res = raymarch.sense(world, pos, yaw, types)
        self.assertEqual(tuple(res.free_obs.shape), (2, 1, 48, 48))
        self.assertEqual(tuple(res.occ_obs.shape), (2, 1, 48, 48))
        self.assertEqual(tuple(res.sector_scan.shape), (2, r, raymarch.SCAN_SECTORS))
        self.assertTrue(bool((res.sector_scan >= 0).all()) and bool((res.sector_scan <= 1).all()))
        self.assertTrue(bool(torch.isfinite(res.sector_scan).all()))

    def test_beam_specs_come_from_shared_spec(self):
        for t in (shared_spec.TYPE_LOCOBOT, shared_spec.TYPE_STRETCH):
            angles = raymarch.beam_body_angles(t)
            self.assertEqual(int(angles.shape[0]), int(shared_spec.LIDAR[t]["n_beams"]))
            self.assertAlmostEqual(raymarch.lidar_range(t), float(shared_spec.LIDAR[t]["range"]))
            # spans [angle_min, angle_max) with no wrap-around duplicate
            self.assertGreaterEqual(float(angles[0]), float(shared_spec.LIDAR[t]["angle_min"]) - 1e-6)
            self.assertLess(float(angles[-1]), float(shared_spec.LIDAR[t]["angle_max"]) + 1e-6)


class WallOcclusionTests(unittest.TestCase):
    def test_no_free_leak_behind_wall(self):
        cell = 0.2
        world = _empty_world(batch=1, h=48, w=48, cell=cell)
        world.solid[0, 0, :, 24] = True  # vertical wall at col 24, all rows
        x, y = _cell_center(12, 24, cell)  # robot left of the wall, row 24
        pos = torch.tensor([[[x, y]]], dtype=torch.float32)
        yaw = torch.zeros(1, 1)
        res = raymarch.sense(world, pos, yaw, [shared_spec.TYPE_LOCOBOT])
        # nothing behind the wall (cols >= 25) is ever seen as free
        self.assertEqual(float(res.free_obs[0, 0, :, 25:].sum()), 0.0)
        # the wall itself is observed as occupied somewhere
        self.assertGreater(float(res.occ_obs[0, 0, :, 24].sum()), 0.0)
        # cells in front of the wall are seen free
        self.assertGreater(float(res.free_obs[0, 0, 24, 13:24].sum()), 0.0)


class FloorGatingTests(unittest.TestCase):
    def _sense_with_floor(self, hole: bool):
        cell = 0.2
        world = _empty_world(batch=1, h=48, w=48, cell=cell)
        if hole:
            world.floor_support[0, 0, :, 20:25] = False  # unsupported strip (an atrium hole)
        x, y = _cell_center(12, 24, cell)
        pos = torch.tensor([[[x, y]]], dtype=torch.float32)
        yaw = torch.zeros(1, 1)  # facing +x, straight across the strip
        return raymarch.sense(world, pos, yaw, [shared_spec.TYPE_LOCOBOT])

    def test_rays_over_hole_do_not_mark_free(self):
        hole = self._sense_with_floor(hole=True)
        control = self._sense_with_floor(hole=False)
        # a cell right of the robot, inside the hole strip, on the +x ray path
        self.assertEqual(float(hole.free_obs[0, 0, 24, 22]), 0.0)
        self.assertGreater(float(control.free_obs[0, 0, 24, 22]), 0.0)
        # entire unsupported strip records no FREE observations
        self.assertEqual(float(hole.free_obs[0, 0, :, 20:25].sum()), 0.0)
        # supported cells beyond the hole are still reachable/free in the control
        self.assertGreater(float(control.free_obs[0, 0, 24, 26:30].sum()), 0.0)


class DedupTests(unittest.TestCase):
    def test_counts_invariant_to_step_size(self):
        # A single ray must contribute at most 1 to any cell: halving the march step must not inflate
        # the total free-observation count (up to boundary rounding).
        world = _empty_world(batch=1, h=40, w=40, cell=0.2)
        x, y = _cell_center(20, 20)
        pos = torch.tensor([[[x, y]]], dtype=torch.float32)
        yaw = torch.zeros(1, 1)
        coarse = raymarch.sense(world, pos, yaw, [shared_spec.TYPE_LOCOBOT], step_frac=0.5)
        fine = raymarch.sense(world, pos, yaw, [shared_spec.TYPE_LOCOBOT], step_frac=0.125)
        cs = float(coarse.free_obs.sum())
        fs = float(fine.free_obs.sum())
        self.assertGreater(cs, 0.0)
        # within 15% despite a 4x finer step -> counts are per-cell-per-ray, not per-substep
        self.assertLess(abs(cs - fs) / cs, 0.15)
        # every cell count is a whole number and never exceeds the number of beams
        n_beams = int(shared_spec.LIDAR[shared_spec.TYPE_LOCOBOT]["n_beams"])
        self.assertTrue(bool((coarse.free_obs <= n_beams).all()))
        self.assertTrue(torch.allclose(coarse.free_obs, coarse.free_obs.round()))


class EmptyWorldTests(unittest.TestCase):
    def test_robot_cell_and_ring_are_free(self):
        world = _empty_world(batch=1, h=48, w=48, cell=0.2)
        x, y = _cell_center(24, 24)
        pos = torch.tensor([[[x, y]]], dtype=torch.float32)
        yaw = torch.zeros(1, 1)
        res = raymarch.sense(world, pos, yaw, [shared_spec.TYPE_LOCOBOT])
        # robot's own cell is crossed by every beam -> large free count
        self.assertGreater(float(res.free_obs[0, 0, 24, 24]), 10.0)
        # no occupancy anywhere in an empty (bounded) world -> hits are only the world edge (masked)
        self.assertEqual(float(res.occ_obs.sum()), 0.0)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
