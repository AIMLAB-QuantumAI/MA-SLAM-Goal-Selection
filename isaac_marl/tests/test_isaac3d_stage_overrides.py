"""Pure/static tests for the project-owned USD instance-boundary override."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import unittest

from isaac_marl.integrations.isaac3d_goal.errors import (
    Isaac3DContractError,
    Isaac3DSceneError,
)
from isaac_marl.integrations.isaac3d_goal.stage_overrides import (
    LOCOBOT_BUMP_CASTER_COLLISION_PRIM,
    PLANAR_ROOT_JOINT_NAME,
    STRETCH_BASE_MESH_COLLISION_PRIM,
    STRETCH_BASE_SPHERE_COLLISION_PRIM,
    configure_locobot_support_collision,
    configure_planar_root_rotation_lock,
    configure_stretch_base_mesh_collision,
    configure_stretch_frictionless_sphere_support,
    configure_stretch_support_collision,
    locobot_bump_caster_runtime_prim,
    planar_root_runtime_prim,
    stretch_base_mesh_runtime_prim,
    stretch_base_sphere_runtime_prim,
)


ROOT = Path(__file__).resolve().parents[2]
PHYSICS_SESSION = (
    ROOT / "isaac_marl/isaac_marl/integrations/isaac3d_goal/physics_session.py"
)
PROBE = ROOT / "isaac_marl/tools/probe_isaac3d_support_contacts.py"


class _Attribute:
    def __init__(self) -> None:
        self.value = True

    def Get(self):
        return self.value

    def Set(self, value):
        self.value = value
        return True


class _Prim:
    def __init__(self) -> None:
        self.proxy = True
        self.attribute = _Attribute()
        self.rotation_attribute = _Attribute()
        self.rotation_attribute.value = 0
        self.bound_material_path = ""
        self.limits = {}

    def IsValid(self):
        return True

    def IsInstanceProxy(self):
        return self.proxy

    def HasAPI(self, api):
        return api in {_CollisionAPI, _PhysxRigidBodyAPI}


class _Stage:
    def __init__(self, path: str) -> None:
        self.path = path
        self.prim = _Prim()
        self.prims = {path: self.prim}
        self.materials = {}

    def GetPrimAtPath(self, path: str):
        if path in self.prims:
            return self.prims[path]
        if path in self.materials:
            return self.materials[path]
        return _InvalidPrim()


class _InvalidPrim:
    def IsValid(self):
        return False


class _Relationship:
    def __init__(self) -> None:
        self.targets = []

    def SetTargets(self, targets):
        self.targets = list(targets)
        return True

    def GetTargets(self):
        return list(self.targets)


class _Joint:
    def __init__(self, prim):
        self.prim = prim
        self.body1 = _Relationship()
        self.excluded = _Attribute()
        self.excluded.value = False

    def __bool__(self):
        return True

    def GetPrim(self):
        return self.prim

    def CreateBody1Rel(self):
        return self.body1

    def CreateExcludeFromArticulationAttr(self, value):
        self.excluded.value = value
        return self.excluded


class _JointSchema:
    @staticmethod
    def Define(stage, path):
        prim = _Prim()
        prim.proxy = False
        stage.prims[path] = prim
        joint = _Joint(prim)
        prim.joint = joint
        return joint


class _LimitAPI:
    def __init__(self, prim, axis):
        self.prim = prim
        self.axis = axis
        self.low = _Attribute()
        self.high = _Attribute()

    @staticmethod
    def Apply(prim, axis):
        value = _LimitAPI(prim, axis)
        prim.limits[axis] = value
        return value

    def CreateLowAttr(self, value):
        self.low.value = value
        return self.low

    def CreateHighAttr(self, value):
        self.high.value = value
        return self.high


class _DriveAPI:
    def __init__(self, prim, axis):
        self.prim = prim
        self.axis = axis
        self.values = {}

    @staticmethod
    def Apply(prim, axis):
        value = _DriveAPI(prim, axis)
        if not hasattr(prim, "drives"):
            prim.drives = {}
        prim.drives[axis] = value
        return value

    def _set(self, name, value):
        self.values[name] = value
        attribute = _Attribute()
        attribute.value = value
        return attribute

    def CreateTypeAttr(self, value):
        return self._set("type", value)

    def CreateMaxForceAttr(self, value):
        return self._set("max_force", value)

    def CreateTargetPositionAttr(self, value):
        return self._set("target_position_deg", value)

    def CreateStiffnessAttr(self, value):
        return self._set("stiffness", value)

    def CreateDampingAttr(self, value):
        return self._set("damping", value)


class _MaterialPrim:
    def __init__(self, attributes):
        self.attributes = {name: SimpleNamespace(Get=lambda value=value: value) for name, value in attributes.items()}

    def IsValid(self):
        return True

    def GetAttribute(self, name):
        return self.attributes[name]


class _DirectBinding:
    def __init__(self, path):
        self.path = path

    def GetMaterialPath(self):
        return self.path


class _MaterialBindingAPI:
    def __init__(self, prim):
        self.prim = prim

    def GetDirectBinding(self, *, materialPurpose):
        if materialPurpose != "physics":
            raise AssertionError(materialPurpose)
        return _DirectBinding(self.prim.bound_material_path)


class _UsdShade:
    MaterialBindingAPI = _MaterialBindingAPI


class _CollisionAPI:
    def __init__(self, prim: _Prim) -> None:
        self.prim = prim

    def GetCollisionEnabledAttr(self):
        return self.prim.attribute


class _UsdPhysics:
    CollisionAPI = _CollisionAPI
    Joint = _JointSchema
    D6Joint = _JointSchema
    LimitAPI = _LimitAPI
    DriveAPI = _DriveAPI


class _PhysxRigidBodyAPI:
    def __init__(self, prim: _Prim) -> None:
        self.prim = prim

    def GetLockedRotAxisAttr(self):
        return self.prim.rotation_attribute


class _PhysxSchema:
    PhysxRigidBodyAPI = _PhysxRigidBodyAPI


class StageOverrideTests(unittest.TestCase):
    def setUp(self):
        self.spawn = "/World/Task019/Robots/robot_0"
        self.path = locobot_bump_caster_runtime_prim(
            self.spawn, "/locobot", "locobot"
        )
        self.stage = _Stage(self.path)

    def test_exact_runtime_path_and_locobot_only_guard(self):
        self.assertEqual(
            LOCOBOT_BUMP_CASTER_COLLISION_PRIM,
            "/locobot/locobot_bump_caster_link/collisions/bump_caster/node_STL_BINARY_",
        )
        self.assertEqual(
            self.path,
            self.spawn
            + "/locobot_bump_caster_link/collisions/bump_caster/node_STL_BINARY_",
        )
        with self.assertRaises(Isaac3DContractError):
            locobot_bump_caster_runtime_prim(
                "/World/Task019/Robots/robot_3", "/stretch", "stretch"
            )

    def test_deinstances_before_authoring_collision(self):
        calls = []

        def make_uninstanceable(path, *, stage):
            calls.append((path, stage))
            stage.prim.proxy = False

        record = configure_locobot_support_collision(
            stage=self.stage,
            spawn_root=self.spawn,
            default_prim="/locobot",
            robot_key="locobot",
            make_uninstanceable=make_uninstanceable,
            usd_physics=_UsdPhysics,
        )
        self.assertEqual(calls, [(self.spawn, self.stage)])
        self.assertFalse(self.stage.prim.attribute.value)
        self.assertFalse(record["collision_enabled_after"])
        self.assertFalse(record["instance_proxy_after"])

    def test_stretch_planar_root_lock_is_exact_xy_only_and_fails_closed(self):
        root = planar_root_runtime_prim(
            self.spawn, "/locobot", "/locobot/base_link"
        )
        self.assertEqual(root, self.spawn + "/base_link")
        stage = _Stage(root)
        stage.prim.proxy = False
        record = configure_planar_root_rotation_lock(
            stage=stage,
            spawn_root=self.spawn,
            default_prim="/locobot",
            constraint_body_prim="/locobot/base_link",
            robot_key="stretch",
            physx_schema=_PhysxSchema,
            usd_physics=_UsdPhysics,
        )
        self.assertEqual(stage.prim.rotation_attribute.value, 0)
        self.assertEqual(record["joint_schema"], "PhysicsJoint+LimitAPI(D6)")
        self.assertEqual(record["locked_rotation_axes"], ["X", "Y"])
        self.assertEqual(record["unlocked_rotation_axes"], ["Z"])
        self.assertEqual(record["locked_translation_axis_mask"], 0)
        self.assertEqual(
            record["joint_path"], self.spawn + "/" + PLANAR_ROOT_JOINT_NAME
        )
        self.assertEqual(record["joint_body1"], root)
        self.assertEqual(record["joint_locked_limits"], {
            "rotX": {"low": 1.0, "high": -1.0},
            "rotY": {"low": 1.0, "high": -1.0},
        })
        self.assertEqual(set(record["joint_free_limits"]), {
            "transX", "transY", "transZ", "rotZ"
        })
        self.assertTrue(all(
            limits == {"low": "-inf", "high": "+inf"}
            for limits in record["joint_free_limits"].values()
        ))
        self.assertEqual(
            record["joint_free_dofs"], ["transX", "transY", "transZ", "rotZ"]
        )
        stage.prim.proxy = True
        with self.assertRaises(Isaac3DSceneError):
            configure_planar_root_rotation_lock(
                stage=stage,
                spawn_root=self.spawn,
                default_prim="/locobot",
                constraint_body_prim="/locobot/base_link",
                robot_key="stretch",
                physx_schema=_PhysxSchema,
                usd_physics=_UsdPhysics,
            )

    def test_locobot_planar_root_delegates_to_projection_without_joint(self):
        root = planar_root_runtime_prim(
            self.spawn, "/locobot", "/locobot/locobot_base_link"
        )
        stage = _Stage(root)
        stage.prim.proxy = False
        record = configure_planar_root_rotation_lock(
            stage=stage,
            spawn_root=self.spawn,
            default_prim="/locobot",
            constraint_body_prim="/locobot/locobot_base_link",
            robot_key="locobot",
            physx_schema=_PhysxSchema,
            usd_physics=_UsdPhysics,
        )
        self.assertEqual(stage.prim.rotation_attribute.value, 0)
        self.assertEqual(root, self.spawn + "/locobot_base_link")
        self.assertIsNone(record["joint_body1"])
        self.assertEqual(
            record["constraint_body_source_prim"], "/locobot/locobot_base_link"
        )
        self.assertEqual(record["mode"], "roll_pitch_state_projection")
        self.assertIsNone(record["joint_schema"])
        self.assertEqual(record["locked_rotation_axes"], ["X", "Y"])
        self.assertEqual(record["driven_rotation_axes"], [])
        self.assertEqual(record["externally_stabilized_rotation_axes"], ["X", "Y"])
        self.assertEqual(record["joint_locked_limits"], {})
        self.assertEqual(record["joint_free_limits"], {})
        self.assertEqual(record["joint_upright_drives"], {})
        self.assertEqual(
            record["solver_constraint"],
            "post-PhysX roll/pitch-only state projection",
        )
        self.assertIsNone(record["joint_path"])
        self.assertNotIn(self.spawn + "/" + PLANAR_ROOT_JOINT_NAME, stage.prims)

    def test_refuses_to_author_if_deinstancing_did_not_work(self):
        with self.assertRaises(Isaac3DSceneError):
            configure_locobot_support_collision(
                stage=self.stage,
                spawn_root=self.spawn,
                default_prim="/locobot",
                robot_key="locobot",
                make_uninstanceable=lambda path, *, stage: None,
                usd_physics=_UsdPhysics,
            )
        self.assertTrue(self.stage.prim.attribute.value)

    def test_stretch_exact_sphere_override_is_separate_and_fail_closed(self):
        spawn = "/World/Task019/Robots/robot_3"
        path = stretch_base_sphere_runtime_prim(spawn, "/stretch", "stretch")
        self.assertEqual(
            STRETCH_BASE_SPHERE_COLLISION_PRIM,
            "/stretch/base_link/collisions/mesh_1/sphere",
        )
        self.assertEqual(path, spawn + "/base_link/collisions/mesh_1/sphere")
        stage = _Stage(path)

        def make_uninstanceable(value, *, stage):
            self.assertEqual(value, spawn)
            stage.prim.proxy = False

        record = configure_stretch_support_collision(
            stage=stage,
            spawn_root=spawn,
            default_prim="/stretch",
            robot_key="stretch",
            make_uninstanceable=make_uninstanceable,
            usd_physics=_UsdPhysics,
        )
        self.assertFalse(stage.prim.attribute.value)
        self.assertEqual(record["collision_path"], path)
        with self.assertRaises(Isaac3DContractError):
            stretch_base_sphere_runtime_prim(spawn, "/locobot", "locobot")

    def test_stretch_exact_main_base_mesh_override_is_separate_and_fail_closed(self):
        spawn = "/World/Task019/Robots/robot_3"
        path = stretch_base_mesh_runtime_prim(spawn, "/stretch", "stretch")
        self.assertEqual(
            STRETCH_BASE_MESH_COLLISION_PRIM,
            "/stretch/base_link/collisions/base_link/node_STL_BINARY_",
        )
        self.assertEqual(
            path,
            spawn + "/base_link/collisions/base_link/node_STL_BINARY_",
        )
        stage = _Stage(path)

        def make_uninstanceable(value, *, stage):
            self.assertEqual(value, spawn)
            stage.prim.proxy = False

        record = configure_stretch_base_mesh_collision(
            stage=stage,
            spawn_root=spawn,
            default_prim="/stretch",
            robot_key="stretch",
            make_uninstanceable=make_uninstanceable,
            usd_physics=_UsdPhysics,
        )
        self.assertFalse(stage.prim.attribute.value)
        self.assertEqual(record["collision_path"], path)
        with self.assertRaises(Isaac3DContractError):
            stretch_base_mesh_runtime_prim(spawn, "/locobot", "locobot")

    def test_stretch_frictionless_sphere_support_is_exact_and_fail_closed(self):
        spawn = "/World/Task019/Robots/robot_3"
        path = stretch_base_sphere_runtime_prim(spawn, "/stretch", "stretch")
        material_path = "/World/Task019/Materials/stretch_caster_3"
        stage = _Stage(path)
        attributes = {
            "physics:staticFriction": 0.0,
            "physics:dynamicFriction": 0.0,
            "physics:restitution": 0.0,
            "physxMaterial:frictionCombineMode": "min",
            "physxMaterial:restitutionCombineMode": "min",
        }

        def spawn_material(value, cfg):
            self.assertEqual(value, material_path)
            material = _MaterialPrim(attributes)
            stage.materials[value] = material
            return material

        def bind_physics_material(prim_path, value, *, stage, stronger_than_descendants):
            self.assertEqual(prim_path, path)
            self.assertEqual(value, material_path)
            self.assertTrue(stronger_than_descendants)
            stage.prim.bound_material_path = value

        def make_uninstanceable(value, *, stage):
            self.assertEqual(value, spawn)
            stage.prim.proxy = False

        record = configure_stretch_frictionless_sphere_support(
            stage=stage,
            spawn_root=spawn,
            default_prim="/stretch",
            robot_key="stretch",
            material_path=material_path,
            material_cfg=SimpleNamespace(func=spawn_material),
            make_uninstanceable=make_uninstanceable,
            bind_physics_material=bind_physics_material,
            usd_physics=_UsdPhysics,
            usd_shade=_UsdShade,
        )
        self.assertTrue(record["collision_enabled_after"])
        self.assertEqual(record["physics_material_path"], material_path)
        self.assertEqual(record["physics:staticFriction"], 0.0)
        self.assertEqual(record["physxMaterial:frictionCombineMode"], "min")

    def test_production_and_probe_share_helper_before_reset(self):
        production = PHYSICS_SESSION.read_text(encoding="utf-8")
        probe = PROBE.read_text(encoding="utf-8")
        call = production.index("configure_locobot_support_collision(", production.index("def setup"))
        self.assertLess(call, production.index("self.sim.reset()", call))
        planar_call = production.index(
            "configure_planar_root_rotation_lock(", production.index("def setup")
        )
        self.assertLess(planar_call, production.index("self.sim.reset()", planar_call))
        self.assertIn('if binding.key == "locobot"', production)
        self.assertIn(
            'args.task_id in {"TERRA-019A4", "TERRA-019A5", "TERRA-019A6", "TERRA-019A8", "TERRA-019A9", "TERRA-019A10", "TERRA-019A11", "TERRA-019A12", "TERRA-019A13", "TERRA-019A14", "TERRA-019A15", "TERRA-019A16", "TERRA-019A17"}',
            probe,
        )
        step_source = production[
            production.index("    def step_commands(") : production.index(
                "    @property", production.index("    def step_commands(")
            )
        ]
        self.assertNotIn("write_root_pose", step_source)
        self.assertNotIn("write_joint_state", step_source)
        self.assertNotIn("instantaneous_wrench_composer", production)
        self.assertNotIn("marl_explore", production)


if __name__ == "__main__":
    unittest.main(verbosity=2)
