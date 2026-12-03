"""Project-layer USD overrides for immutable referenced robot assets."""
from __future__ import annotations

from collections.abc import Callable
import math

from .asset_contract import runtime_relative_prim
from .errors import Isaac3DContractError, Isaac3DSceneError


LOCOBOT_BUMP_CASTER_COLLISION_PRIM = (
    "/locobot/locobot_bump_caster_link/collisions/bump_caster/node_STL_BINARY_"
)
STRETCH_BASE_SPHERE_COLLISION_PRIM = "/stretch/base_link/collisions/mesh_1/sphere"
STRETCH_BASE_MESH_COLLISION_PRIM = (
    "/stretch/base_link/collisions/base_link/node_STL_BINARY_"
)
PLANAR_ROOT_JOINT_NAME = "PlanarRootJoint"


def planar_root_runtime_prim(
    spawn_root: str,
    default_prim: str,
    constraint_body_prim: str,
) -> str:
    return runtime_relative_prim(spawn_root, default_prim, constraint_body_prim)


def configure_planar_root_rotation_lock(
    *,
    stage: object,
    spawn_root: str,
    default_prim: str,
    constraint_body_prim: str,
    robot_key: str,
    physx_schema: object,
    usd_physics: object,
) -> dict[str, object]:
    """Configure the robot-type-specific upright boundary.

    LoCoBot delegates its never-tip boundary to the physical-session roll/pitch
    projection and therefore creates no world joint. Stretch keeps the runtime's
    generic PhysicsJoint D6 representation with explicit axes.
    """

    if robot_key not in {"locobot", "stretch"}:
        raise Isaac3DContractError(f"unsupported planar root robot key: {robot_key!r}")

    root_path = planar_root_runtime_prim(
        spawn_root, default_prim, constraint_body_prim
    )
    prim = stage.GetPrimAtPath(root_path)
    if not prim.IsValid() or prim.IsInstanceProxy():
        raise Isaac3DSceneError(
            f"articulation root is not editable for planar lock: {root_path}"
        )
    if not prim.HasAPI(physx_schema.PhysxRigidBodyAPI):
        raise Isaac3DSceneError(
            f"articulation root lacks PhysxRigidBodyAPI: {root_path}"
        )
    api = physx_schema.PhysxRigidBodyAPI(prim)
    attribute = api.GetLockedRotAxisAttr()
    before = int(attribute.Get() or 0)
    expected_mask = 0
    if not attribute.Set(expected_mask):
        raise Isaac3DSceneError(f"failed to author planar root mode: {root_path}")
    after = int(attribute.Get() or 0)
    if after != expected_mask:
        raise Isaac3DSceneError(
            f"planar root mode differs at {root_path}: {after}"
        )

    if robot_key == "locobot":
        return {
            "spawn_root": spawn_root,
            "root_prim_path": root_path,
            "constraint_body_source_prim": constraint_body_prim,
            "instance_proxy_after": False,
            "locked_rotation_axis_mask_before": before,
            "locked_rotation_axis_mask_after": after,
            "robot_key": robot_key,
            "mode": "roll_pitch_state_projection",
            "joint_schema": None,
            "locked_rotation_axes": ["X", "Y"],
            "driven_rotation_axes": [],
            "externally_stabilized_rotation_axes": ["X", "Y"],
            "unlocked_rotation_axes": ["Z"],
            "locked_translation_axis_mask": 0,
            "solver_constraint": "post-PhysX roll/pitch-only state projection",
            "joint_path": None,
            "joint_body0": None,
            "joint_body1": None,
            "joint_excluded_from_articulation": None,
            "joint_locked_limits": {},
            "joint_free_limits": {},
            "joint_upright_drives": {},
            "joint_free_dofs": [],
        }

    joint_path = f"{spawn_root}/{PLANAR_ROOT_JOINT_NAME}"
    existing = stage.GetPrimAtPath(joint_path)
    if existing.IsValid():
        raise Isaac3DSceneError(f"planar root joint already exists: {joint_path}")
    joint = usd_physics.Joint.Define(stage, joint_path)
    if not joint or not joint.GetPrim().IsValid():
        raise Isaac3DSceneError(f"failed to define planar root joint: {joint_path}")
    if not joint.CreateBody1Rel().SetTargets([root_path]):
        raise Isaac3DSceneError(f"failed to bind planar root joint: {joint_path}")
    excluded = joint.CreateExcludeFromArticulationAttr(True)
    if excluded.Get() is not True:
        raise Isaac3DSceneError(
            f"planar root joint was not excluded from articulation: {joint_path}"
        )
    limits: dict[str, dict[str, float]] = {}
    for axis in ("rotX", "rotY"):
        limit = usd_physics.LimitAPI.Apply(joint.GetPrim(), axis)
        low = limit.CreateLowAttr(1.0)
        high = limit.CreateHighAttr(-1.0)
        if float(low.Get()) != 1.0 or float(high.Get()) != -1.0:
            raise Isaac3DSceneError(
                f"planar root joint limit differs for {axis}: {joint_path}"
            )
        limits[axis] = {"low": 1.0, "high": -1.0}
    free_limits: dict[str, dict[str, str]] = {}
    for axis in ("transX", "transY", "transZ", "rotZ"):
        limit = usd_physics.LimitAPI.Apply(joint.GetPrim(), axis)
        low = limit.CreateLowAttr(-math.inf)
        high = limit.CreateHighAttr(math.inf)
        if not math.isinf(float(low.Get())) or float(low.Get()) >= 0.0:
            raise Isaac3DSceneError(
                f"D6 free lower limit differs for {axis}: {joint_path}"
            )
        if not math.isinf(float(high.Get())) or float(high.Get()) <= 0.0:
            raise Isaac3DSceneError(
                f"D6 free upper limit differs for {axis}: {joint_path}"
            )
        free_limits[axis] = {"low": "-inf", "high": "+inf"}
    return {
        "spawn_root": spawn_root,
        "root_prim_path": root_path,
        "constraint_body_source_prim": constraint_body_prim,
        "instance_proxy_after": False,
        "locked_rotation_axis_mask_before": before,
        "locked_rotation_axis_mask_after": after,
        "robot_key": robot_key,
        "mode": "exact_roll_pitch_lock",
        "joint_schema": "PhysicsJoint+LimitAPI(D6)",
        "locked_rotation_axes": ["X", "Y"],
        "driven_rotation_axes": [],
        "externally_stabilized_rotation_axes": [],
        "unlocked_rotation_axes": ["Z"],
        "locked_translation_axis_mask": 0,
        "solver_constraint": "world-to-root D6",
        "joint_path": joint_path,
        "joint_body0": "world",
        "joint_body1": root_path,
        "joint_excluded_from_articulation": True,
        "joint_locked_limits": limits,
        "joint_free_limits": free_limits,
        "joint_upright_drives": {},
        "joint_free_dofs": ["transX", "transY", "transZ", "rotZ"],
    }


def locobot_bump_caster_runtime_prim(
    spawn_root: str,
    default_prim: str,
    robot_key: str,
) -> str:
    if robot_key != "locobot":
        raise Isaac3DContractError("bump-caster override is LoCoBot-only")
    return runtime_relative_prim(
        spawn_root,
        default_prim,
        LOCOBOT_BUMP_CASTER_COLLISION_PRIM,
    )


def configure_locobot_support_collision(
    *,
    stage: object,
    spawn_root: str,
    default_prim: str,
    robot_key: str,
    make_uninstanceable: Callable[..., None],
    usd_physics: object,
) -> dict[str, object]:
    """De-instance one LoCoBot reference and disable only its bump-caster collision."""

    collision_path = locobot_bump_caster_runtime_prim(
        spawn_root, default_prim, robot_key
    )
    make_uninstanceable(spawn_root, stage=stage)
    prim = stage.GetPrimAtPath(collision_path)
    if not prim.IsValid() or prim.IsInstanceProxy():
        raise Isaac3DSceneError(
            f"LoCoBot bump-caster prim is not editable after de-instancing: {collision_path}"
        )
    if not prim.HasAPI(usd_physics.CollisionAPI):
        raise Isaac3DSceneError(
            f"LoCoBot bump-caster prim lacks CollisionAPI: {collision_path}"
        )
    collision = usd_physics.CollisionAPI(prim)
    attribute = collision.GetCollisionEnabledAttr()
    before = attribute.Get()
    if not attribute.Set(False) or attribute.Get() is not False:
        raise Isaac3DSceneError(
            f"failed to disable LoCoBot bump-caster collision: {collision_path}"
        )
    return {
        "spawn_root": spawn_root,
        "collision_path": collision_path,
        "instance_proxy_after": False,
        "collision_enabled_before": before,
        "collision_enabled_after": False,
    }


def stretch_base_sphere_runtime_prim(
    spawn_root: str,
    default_prim: str,
    robot_key: str,
) -> str:
    if robot_key != "stretch":
        raise Isaac3DContractError("base-sphere override is Stretch-only")
    return runtime_relative_prim(
        spawn_root,
        default_prim,
        STRETCH_BASE_SPHERE_COLLISION_PRIM,
    )


def configure_stretch_support_collision(
    *,
    stage: object,
    spawn_root: str,
    default_prim: str,
    robot_key: str,
    make_uninstanceable: Callable[..., None],
    usd_physics: object,
) -> dict[str, object]:
    """De-instance one Stretch reference and disable only its ground-reaching sphere."""

    collision_path = stretch_base_sphere_runtime_prim(
        spawn_root, default_prim, robot_key
    )
    make_uninstanceable(spawn_root, stage=stage)
    prim = stage.GetPrimAtPath(collision_path)
    if not prim.IsValid() or prim.IsInstanceProxy():
        raise Isaac3DSceneError(
            f"Stretch base-sphere prim is not editable after de-instancing: {collision_path}"
        )
    if not prim.HasAPI(usd_physics.CollisionAPI):
        raise Isaac3DSceneError(
            f"Stretch base-sphere prim lacks CollisionAPI: {collision_path}"
        )
    collision = usd_physics.CollisionAPI(prim)
    attribute = collision.GetCollisionEnabledAttr()
    before = attribute.Get()
    if not attribute.Set(False) or attribute.Get() is not False:
        raise Isaac3DSceneError(
            f"failed to disable Stretch base-sphere collision: {collision_path}"
        )
    return {
        "spawn_root": spawn_root,
        "collision_path": collision_path,
        "instance_proxy_after": False,
        "collision_enabled_before": before,
        "collision_enabled_after": False,
    }


def configure_stretch_frictionless_sphere_support(
    *,
    stage: object,
    spawn_root: str,
    default_prim: str,
    robot_key: str,
    material_path: str,
    material_cfg: object,
    make_uninstanceable: Callable[..., None],
    bind_physics_material: Callable[..., object],
    usd_physics: object,
    usd_shade: object,
) -> dict[str, object]:
    """Keep the exact Stretch sphere enabled and bind a verified frictionless material."""

    collision_path = stretch_base_sphere_runtime_prim(
        spawn_root, default_prim, robot_key
    )
    make_uninstanceable(spawn_root, stage=stage)
    prim = stage.GetPrimAtPath(collision_path)
    if not prim.IsValid() or prim.IsInstanceProxy():
        raise Isaac3DSceneError(
            f"Stretch base-sphere prim is not editable after de-instancing: {collision_path}"
        )
    if not prim.HasAPI(usd_physics.CollisionAPI):
        raise Isaac3DSceneError(
            f"Stretch base-sphere prim lacks CollisionAPI: {collision_path}"
        )
    collision = usd_physics.CollisionAPI(prim)
    collision_attribute = collision.GetCollisionEnabledAttr()
    collision_before = collision_attribute.Get()
    if collision_before is not True:
        raise Isaac3DSceneError(
            f"Stretch base-sphere collision was not enabled in source: {collision_path}"
        )
    if not collision_attribute.Set(True) or collision_attribute.Get() is not True:
        raise Isaac3DSceneError(
            f"failed to keep Stretch base-sphere collision enabled: {collision_path}"
        )

    material_prim = material_cfg.func(material_path, material_cfg)
    if not material_prim.IsValid():
        raise Isaac3DSceneError(
            f"failed to create Stretch caster physics material: {material_path}"
        )
    bind_physics_material(
        collision_path,
        material_path,
        stage=stage,
        stronger_than_descendants=True,
    )
    binding = usd_shade.MaterialBindingAPI(prim).GetDirectBinding(
        materialPurpose="physics"
    )
    bound_material_path = str(binding.GetMaterialPath())
    if bound_material_path != material_path:
        raise Isaac3DSceneError(
            f"Stretch caster physics material did not bind exactly: {bound_material_path}"
        )
    expected_attributes: dict[str, object] = {
        "physics:staticFriction": 0.0,
        "physics:dynamicFriction": 0.0,
        "physics:restitution": 0.0,
        "physxMaterial:frictionCombineMode": "min",
        "physxMaterial:restitutionCombineMode": "min",
    }
    authored_attributes = {
        name: material_prim.GetAttribute(name).Get() for name in expected_attributes
    }
    if authored_attributes != expected_attributes:
        raise Isaac3DSceneError(
            f"Stretch caster physics material attributes differ: {authored_attributes}"
        )
    return {
        "spawn_root": spawn_root,
        "collision_path": collision_path,
        "instance_proxy_after": False,
        "collision_enabled_before": collision_before,
        "collision_enabled_after": True,
        "physics_material_path": material_path,
        "physics_material_binding_strength": "strongerThanDescendants",
        **authored_attributes,
    }


def stretch_base_mesh_runtime_prim(
    spawn_root: str,
    default_prim: str,
    robot_key: str,
) -> str:
    if robot_key != "stretch":
        raise Isaac3DContractError("base-mesh override is Stretch-only")
    return runtime_relative_prim(
        spawn_root,
        default_prim,
        STRETCH_BASE_MESH_COLLISION_PRIM,
    )


def configure_stretch_base_mesh_collision(
    *,
    stage: object,
    spawn_root: str,
    default_prim: str,
    robot_key: str,
    make_uninstanceable: Callable[..., None],
    usd_physics: object,
) -> dict[str, object]:
    """Disable only the replacement ground-reaching Stretch main base mesh."""

    collision_path = stretch_base_mesh_runtime_prim(
        spawn_root, default_prim, robot_key
    )
    make_uninstanceable(spawn_root, stage=stage)
    prim = stage.GetPrimAtPath(collision_path)
    if not prim.IsValid() or prim.IsInstanceProxy():
        raise Isaac3DSceneError(
            f"Stretch base-mesh prim is not editable after de-instancing: {collision_path}"
        )
    if not prim.HasAPI(usd_physics.CollisionAPI):
        raise Isaac3DSceneError(
            f"Stretch base-mesh prim lacks CollisionAPI: {collision_path}"
        )
    collision = usd_physics.CollisionAPI(prim)
    attribute = collision.GetCollisionEnabledAttr()
    before = attribute.Get()
    if not attribute.Set(False) or attribute.Get() is not False:
        raise Isaac3DSceneError(
            f"failed to disable Stretch base-mesh collision: {collision_path}"
        )
    return {
        "spawn_root": spawn_root,
        "collision_path": collision_path,
        "instance_proxy_after": False,
        "collision_enabled_before": before,
        "collision_enabled_after": False,
    }


__all__ = [
    "LOCOBOT_BUMP_CASTER_COLLISION_PRIM",
    "PLANAR_ROOT_JOINT_NAME",
    "STRETCH_BASE_MESH_COLLISION_PRIM",
    "STRETCH_BASE_SPHERE_COLLISION_PRIM",
    "configure_locobot_support_collision",
    "configure_planar_root_rotation_lock",
    "configure_stretch_base_mesh_collision",
    "configure_stretch_frictionless_sphere_support",
    "configure_stretch_support_collision",
    "locobot_bump_caster_runtime_prim",
    "planar_root_runtime_prim",
    "stretch_base_mesh_runtime_prim",
    "stretch_base_sphere_runtime_prim",
]
