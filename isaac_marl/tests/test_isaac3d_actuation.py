"""Pure/static tests for the TERRA-019A5 wheel-actuation selection."""
from __future__ import annotations

from pathlib import Path
import unittest

from isaac_marl.integrations.isaac3d_goal.actuation import (
    LOCOBOT_EXPLICIT_WHEEL_ARMATURE,
    LOCOBOT_EXPLICIT_WHEEL_DAMPING,
    LOCOBOT_EXPLICIT_WHEEL_EFFORT_LIMIT,
    STRETCH_EXPLICIT_WHEEL_ARMATURE,
    STRETCH_EXPLICIT_WHEEL_DAMPING,
    STRETCH_EXPLICIT_WHEEL_EFFORT_LIMIT,
    WHEEL_SIM_VELOCITY_LIMIT,
    make_wheel_actuator_cfg,
    wheel_target_polarity,
)
from isaac_marl.integrations.isaac3d_goal.errors import Isaac3DContractError


ROOT = Path(__file__).resolve().parents[2]
PHYSICS_SESSION = ROOT / "isaac_marl/isaac_marl/integrations/isaac3d_goal/physics_session.py"
PROBE = ROOT / "isaac_marl/tools/probe_isaac3d_support_contacts.py"


class _Cfg:
    def __init__(self, kind: str, **values):
        self.kind = kind
        self.values = values


def _implicit(**values):
    return _Cfg("implicit", **values)


def _ideal_pd(**values):
    return _Cfg("ideal_pd", **values)


class ActuationSelectionTests(unittest.TestCase):
    def test_locobot_is_explicit_with_frozen_bounded_parameters(self):
        cfg = make_wheel_actuator_cfg(
            "locobot",
            ("left_wheel_joint", "right_wheel_joint"),
            implicit_cfg_type=_implicit,
            ideal_pd_cfg_type=_ideal_pd,
        )
        self.assertEqual(cfg.kind, "ideal_pd")
        self.assertEqual(
            cfg.values,
            {
                "joint_names_expr": ["left_wheel_joint", "right_wheel_joint"],
                "effort_limit": LOCOBOT_EXPLICIT_WHEEL_EFFORT_LIMIT,
                "effort_limit_sim": LOCOBOT_EXPLICIT_WHEEL_EFFORT_LIMIT,
                "velocity_limit_sim": WHEEL_SIM_VELOCITY_LIMIT,
                "stiffness": 0.0,
                "damping": LOCOBOT_EXPLICIT_WHEEL_DAMPING,
                "armature": LOCOBOT_EXPLICIT_WHEEL_ARMATURE,
            },
        )

    def test_stretch_is_explicit_with_predeclared_bounded_parameters(self):
        cfg = make_wheel_actuator_cfg(
            "stretch",
            ("joint_left_wheel", "joint_right_wheel"),
            implicit_cfg_type=_implicit,
            ideal_pd_cfg_type=_ideal_pd,
        )
        self.assertEqual(cfg.kind, "ideal_pd")
        self.assertEqual(
            cfg.values,
            {
                "joint_names_expr": ["joint_left_wheel", "joint_right_wheel"],
                "effort_limit": STRETCH_EXPLICIT_WHEEL_EFFORT_LIMIT,
                "effort_limit_sim": STRETCH_EXPLICIT_WHEEL_EFFORT_LIMIT,
                "velocity_limit_sim": WHEEL_SIM_VELOCITY_LIMIT,
                "stiffness": 0.0,
                "damping": STRETCH_EXPLICIT_WHEEL_DAMPING,
                "armature": STRETCH_EXPLICIT_WHEEL_ARMATURE,
            },
        )

    def test_invalid_robot_or_joint_contract_fails_closed(self):
        common = {"implicit_cfg_type": _implicit, "ideal_pd_cfg_type": _ideal_pd}
        with self.assertRaises(Isaac3DContractError):
            make_wheel_actuator_cfg("unknown", ("left", "right"), **common)
        with self.assertRaises(Isaac3DContractError):
            make_wheel_actuator_cfg("locobot", ("same", "same"), **common)
        with self.assertRaises(Isaac3DContractError):
            make_wheel_actuator_cfg("locobot", ("left",), **common)

    def test_robot_specific_wheel_target_polarity_is_exact_and_fails_closed(self):
        self.assertEqual(wheel_target_polarity("locobot"), (1.0, 1.0))
        self.assertEqual(wheel_target_polarity("stretch"), (1.0, 1.0))
        with self.assertRaises(Isaac3DContractError):
            wheel_target_polarity("unknown")

    def test_production_and_a5_a6_a8_a9_a10_a11_probes_share_helpers_without_root_writes(self):
        production = PHYSICS_SESSION.read_text(encoding="utf-8")
        probe = PROBE.read_text(encoding="utf-8")
        self.assertIn("make_wheel_actuator_cfg(", production)
        self.assertIn(
            'args.task_id in {"TERRA-019A5", "TERRA-019A6", "TERRA-019A8", "TERRA-019A9", "TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}', probe
        )
        self.assertIn("make_wheel_actuator_cfg(", probe)
        self.assertIn(
            'args.task_id in {"TERRA-019A4", "TERRA-019A5", "TERRA-019A6", "TERRA-019A8", "TERRA-019A9", "TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}',
            probe,
        )
        self.assertIn('"task_stabilization_changes": 1', probe)
        self.assertEqual(LOCOBOT_EXPLICIT_WHEEL_ARMATURE, 0.01)
        self.assertEqual(STRETCH_EXPLICIT_WHEEL_ARMATURE, 0.01)
        self.assertEqual(STRETCH_EXPLICIT_WHEEL_DAMPING, 2.0)
        self.assertEqual(STRETCH_EXPLICIT_WHEEL_EFFORT_LIMIT, 2.0)
        self.assertIn('"task_stretch_drive_changes": 1', probe)
        self.assertIn('"task_stretch_gain_changes": 1', probe)
        self.assertIn('"task_stretch_effort_changes": 1', probe)
        self.assertIn('"task_stretch_polarity_changes": 1', probe)
        self.assertIn('"task_stretch_right_polarity_changes": 1', probe)
        self.assertIn('"task_stretch_support_changes": 1', probe)
        self.assertIn('"task_stretch_base_mesh_changes": 1', probe)
        self.assertIn('"task_stretch_frictionless_support_changes": 1', probe)
        self.assertIn('"task_stretch_damping2_changes": 1', probe)
        self.assertIn('"task_stretch_same_sign_changes": 1', probe)
        self.assertIn("wheel_target_polarity(", production)
        self.assertIn("wheel_target_polarity(", probe)
        step_source = production[
            production.index("    def step_commands(") : production.index(
                "    @property", production.index("    def step_commands(")
            )
        ]
        self.assertNotIn("write_root_pose", step_source)
        self.assertNotIn("write_joint_state", step_source)
        self.assertNotIn("marl_explore", production)


if __name__ == "__main__":
    unittest.main(verbosity=2)
