"""Pure/static tests for the TERRA-019A2 diagnostic-only probe."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "isaac_marl" / "tools" / "probe_isaac3d_drive_coupling.py"
SPEC = importlib.util.spec_from_file_location("terra019a2_probe", TOOL)
assert SPEC is not None and SPEC.loader is not None
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def _metadata() -> dict:
    wheel = {"colliders": [{"valid": True, "collision_enabled": True}], "geometry": {"estimated_radius_m": 0.035}}
    return {
        "control_dt_s": 0.1,
        "contact_view": {"valid": True},
        "robots": [
            {"root": {"fixed_base": False, "kinematic_enabled": False}, "configured_wheel_radius_m": 0.035,
             "drive": {"effort_limit_sim": [[100.0, 100.0]]}, "wheels": {"left": wheel, "right": wheel}}
        ],
    }


def _rows(contact_force: float = 20.0, slip: float = 0.0, opposite: bool = False) -> list[dict]:
    rows=[]
    for tick in range(4):
        surfaces=(0.1,-0.1) if opposite else (0.1,0.1)
        wheels=[]
        for side,value in zip(("left","right"),surfaces):
            wheels.append({"side":side,"command_radps":2.0,"measured_radps":2.0,"actuation_effort_nm":1.0,
                           "surface_speed_forward_mps":value,"slip_ratio":slip,"contact":{"net_force_norm_n":contact_force}})
        rows.append({"phase":"low_speed_straight","robots":[{"robot_index":0,"command_body_v_mps":0.1,
                    "root_pose":{"position_xyz":[tick*0.01,0.0,0.0]},"wheels":wheels}]})
    return rows


class PureMathTests(unittest.TestCase):
    def test_wheel_body_round_trip(self):
        left,right=M.wheel_targets(0.2,0.5,0.05,0.3)
        v,w=M.body_from_wheels(left,right,0.05,0.3)
        self.assertAlmostEqual(v,0.2); self.assertAlmostEqual(w,0.5)

    def test_phase_contract(self):
        self.assertEqual([item[0] for item in M.PHASES],["zero","low_speed_straight","medium_speed_straight","reverse","in_place_turn"])
        self.assertEqual(M.TICKS_PER_PHASE,30)

    def test_exactly_one_fixed_root_diagnosis(self):
        metadata=_metadata(); metadata["robots"][0]["root"]["fixed_base"]=True
        diagnosis,metrics=M.classify_diagnosis(metadata,_rows())
        self.assertEqual(diagnosis,"FIXED_OR_KINEMATIC_ROOT"); self.assertTrue(metrics["fixed_or_kinematic"])

    def test_no_contact_diagnosis(self):
        diagnosis,_=M.classify_diagnosis(_metadata(),_rows(contact_force=0.0))
        self.assertEqual(diagnosis,"NO_WHEEL_GROUND_CONTACT")

    def test_opposite_surface_direction_diagnosis(self):
        diagnosis,_=M.classify_diagnosis(_metadata(),_rows(opposite=True))
        self.assertEqual(diagnosis,"WRONG_JOINT_AXIS_OR_SIGN")


class StaticSafetyTests(unittest.TestCase):
    def test_simulation_manager_uses_installed_api(self):
        source=TOOL.read_text(encoding="utf-8")
        self.assertIn("from isaacsim.core.simulation_manager import SimulationManager",source)
        self.assertNotIn("from isaaclab.sim import SimulationManager",source)

    def test_import_has_no_isaac_or_torch_modules(self):
        source=TOOL.read_text(encoding="utf-8")
        prefix=source.split("def _run",1)[0]
        self.assertNotIn("from isaaclab.app import",prefix)
        self.assertNotIn("import torch",prefix)

    def test_no_root_pose_write_or_vendor_environment(self):
        source=TOOL.read_text(encoding="utf-8")
        self.assertNotIn("write_root_pose",source)
        self.assertNotIn("ExploreMARLEnv",source)
        self.assertNotIn("marl_explore",source)

    def test_json_rejects_nan(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"x.json"
            M._write_json_exclusive(path,{"x":float("nan")})
            self.assertIsNone(json.loads(path.read_text(encoding="utf-8"))["x"])

    def test_four_plots_are_derived_from_persisted_trace(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            M._write_json_exclusive(root/"metadata.json",{"control_dt_s":0.1})
            M._write_json_exclusive(root/"summary.json",{"diagnosis":"NO_WHEEL_GROUND_CONTACT"})
            with (root/"drive_trace.jsonl").open("x",encoding="utf-8",newline="\n") as handle:
                for tick in range(4):
                    robots=[]
                    for robot in range(4):
                        wheels=[]
                        for side in ("left","right"):
                            wheels.append({"command_radps":1.0,"measured_radps":0.9,
                                           "contact":{"net_force_norm_n":2.0},"slip_ratio":0.1,
                                           "actuation_effort_nm":0.5})
                        robots.append({"root_pose":{"position_xyz":[0.01*tick,0.0,0.0]},
                                       "expected_pose_from_command":[0.02*tick,0.0,0.0],
                                       "expected_pose_from_measured_wheels":[0.018*tick,0.0,0.0],
                                       "wheels":wheels})
                    handle.write(json.dumps({"elapsed_s":0.1*tick,"phase":"low_speed_straight","robots":robots})+"\n")
            self.assertEqual(M._plot(argparse.Namespace(result_root=str(root))),0)
            expected={"wheel_command_vs_measured.png","expected_vs_measured_base_motion.png",
                      "contact_force_and_slip.png","joint_effort_and_velocity.png","figure_manifest.json"}
            self.assertEqual({path.name for path in (root/"figures").iterdir()},expected)


if __name__ == "__main__":
    unittest.main()
