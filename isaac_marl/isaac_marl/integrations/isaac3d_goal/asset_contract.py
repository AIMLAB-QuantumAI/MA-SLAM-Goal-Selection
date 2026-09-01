"""Frozen explicit-path configuration and runtime-observed vendor asset bindings."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any

from .errors import Isaac3DAssetError, Isaac3DContractError


ASSET_SCHEMA = "task019-isaac3d-asset-contract-v1"
ROBOT_COUNT = 4
CANDIDATE_COUNT = 32


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_within(path: Path, parent: Path) -> bool:
    path_key = os.path.normcase(str(path.resolve(strict=False)))
    parent_key = os.path.normcase(str(parent.resolve(strict=False)))
    try:
        return os.path.commonpath((path_key, parent_key)) == parent_key
    except ValueError:
        return False


def require_output_outside_vendor(path: str | Path, environment_root: str | Path) -> Path:
    resolved = Path(path).resolve(strict=False)
    vendor = Path(environment_root).resolve(strict=True)
    if _is_within(resolved, vendor):
        raise Isaac3DContractError(
            f"mutable output must not resolve under immutable environment/**: {resolved}"
        )
    return resolved


@dataclass(frozen=True)
class RobotBinding:
    """Runtime-observed robot names that the physical session must reproduce."""

    key: str
    default_prim: str
    articulation_root_prim: str
    base_body_name: str
    base_body_prim: str
    lidar_body_prim: str
    left_wheel_name: str
    right_wheel_name: str
    left_wheel_contract_index: int
    right_wheel_contract_index: int

    @property
    def wheel_names(self) -> tuple[str, str]:
        return self.left_wheel_name, self.right_wheel_name

    @property
    def wheel_contract_indices(self) -> tuple[int, int]:
        return self.left_wheel_contract_index, self.right_wheel_contract_index


@dataclass(frozen=True)
class Isaac3DGoalConfig:
    """Complete TASK-019 runtime configuration with no CWD or environment selection."""

    repository_root: Path
    environment_root: Path
    world_usd: Path
    textured_world_usd: Path
    locobot_usd: Path
    stretch_usd: Path
    map_pgm: Path
    map_yaml: Path
    asset_contract_json: Path
    result_root: Path
    spawns_xy: tuple[tuple[float, float], ...]
    headings_rad: tuple[float, ...]
    device: str = "cuda:0"
    num_envs: int = 1
    robot_count: int = ROBOT_COUNT
    candidate_count: int = CANDIDATE_COUNT
    physics_dt: float = 1.0 / 60.0
    control_decimation: int = 4
    occupancy_cell: float = 0.1
    occupancy_origin_xy: tuple[float, float] = (-13.0, -10.0)
    occupancy_shape: tuple[int, int] = (180, 260)
    snapshot_shape: tuple[int, int] = (128, 128)
    goal_tolerance: float = 0.35
    option_timeout_s: float = 8.0
    lookahead_m: float = 0.6
    heading_gain: float = 1.8
    linear_gain: float = 0.8
    safety_stop_range_m: float = 0.18
    stop_on_obstacle_contact: bool = False
    max_goal_cost_m: float = 18.0
    robot_types: tuple[int, ...] = (0, 0, 0, 1)
    linear_speed_limits: tuple[float, ...] = (0.30, 0.30, 0.30, 0.25)
    angular_speed_limits: tuple[float, ...] = (1.0, 1.0, 1.0, 0.8)
    wheel_radii: tuple[float, ...] = (0.035, 0.035, 0.035, 0.050)
    wheel_bases: tuple[float, ...] = (0.230, 0.230, 0.230, 0.340)
    lidar_ranges: tuple[float, ...] = (16.0, 16.0, 16.0, 12.0)
    lidar_fov_rad: tuple[float, ...] = (
        2.0 * math.pi,
        2.0 * math.pi,
        2.0 * math.pi,
        5.9,
    )
    lidar_angle_min_rad: tuple[float, ...] = (-math.pi, -math.pi, -math.pi, -0.9)
    lidar_beams: tuple[int, ...] = (360, 360, 360, 288)
    decision_limit: int = 2

    def __post_init__(self) -> None:
        paths = (
            "repository_root",
            "environment_root",
            "world_usd",
            "textured_world_usd",
            "locobot_usd",
            "stretch_usd",
            "map_pgm",
            "map_yaml",
            "asset_contract_json",
            "result_root",
        )
        for field in paths:
            value = getattr(self, field)
            if not isinstance(value, Path) or not value.is_absolute():
                raise Isaac3DContractError(f"{field} must be an explicit absolute pathlib.Path")
        if self.repository_root.resolve(strict=True) == self.environment_root.resolve(strict=True):
            raise Isaac3DContractError("repository_root and environment_root must be distinct")
        for field in (
            "world_usd",
            "textured_world_usd",
            "locobot_usd",
            "stretch_usd",
            "map_pgm",
            "map_yaml",
        ):
            path = getattr(self, field).resolve(strict=True)
            if not path.is_file() or not _is_within(path, self.environment_root):
                raise Isaac3DAssetError(f"{field} must be a file under environment/**: {path}")
        self.asset_contract_json.resolve(strict=True)
        require_output_outside_vendor(self.result_root, self.environment_root)
        if self.num_envs != 1:
            raise Isaac3DContractError("TASK-019 rejects num_envs != 1")
        if self.robot_count != ROBOT_COUNT or self.candidate_count != CANDIDATE_COUNT:
            raise Isaac3DContractError("TASK-019 requires R=4 and K=32")
        if self.device != "cuda:0":
            raise Isaac3DContractError("TASK-019 requires device='cuda:0'")
        if self.physics_dt != 1.0 / 60.0 or self.control_decimation != 4:
            raise Isaac3DContractError("TASK-019 requires dt=1/60 and control decimation=4")
        if not isinstance(self.stop_on_obstacle_contact, bool):
            raise Isaac3DContractError("stop_on_obstacle_contact must be bool")
        if len(self.spawns_xy) != ROBOT_COUNT or len(self.headings_rad) != ROBOT_COUNT:
            raise Isaac3DContractError("spawns_xy and headings_rad must each contain four entries")
        if any(abs(float(value)) > 0.0 for value in self.headings_rad):
            raise Isaac3DContractError("TASK-019 TR000 headings must all be zero")
        for name in (
            "robot_types",
            "linear_speed_limits",
            "angular_speed_limits",
            "wheel_radii",
            "wheel_bases",
            "lidar_ranges",
            "lidar_fov_rad",
            "lidar_angle_min_rad",
            "lidar_beams",
        ):
            if len(getattr(self, name)) != ROBOT_COUNT:
                raise Isaac3DContractError(f"{name} must contain four entries")
        if self.decision_limit not in (2, 12) or self.option_timeout_s != 8.0:
            raise Isaac3DContractError(
                "approved execution requires decision_limit 2 or 12 and 8 s option timeout"
            )


def _required_string(data: dict[str, Any], key: str, context: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise Isaac3DAssetError(f"{context}.{key} must be a non-empty string")
    return value


def load_asset_contract(path: str | Path) -> tuple[dict[str, Any], dict[str, RobotBinding]]:
    """Load and validate the frozen inspection output used by the physical session."""

    contract_path = Path(path).resolve(strict=True)
    try:
        data = json.loads(contract_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Isaac3DAssetError(f"invalid asset contract JSON: {contract_path}: {exc}") from exc
    if data.get("schema_version") != ASSET_SCHEMA or data.get("status") != "PASS":
        raise Isaac3DAssetError(
            f"asset contract must be {ASSET_SCHEMA!r} with PASS status"
        )
    robots = data.get("robots")
    if not isinstance(robots, dict):
        raise Isaac3DAssetError("asset contract robots must be an object")
    bindings: dict[str, RobotBinding] = {}
    for key in ("locobot", "stretch"):
        robot = robots.get(key)
        if not isinstance(robot, dict) or robot.get("minimum_contract_valid") is not True:
            raise Isaac3DAssetError(f"asset contract robot {key!r} is not mechanically valid")
        names = robot.get("wheel_joint_names")
        indices = robot.get("wheel_joint_indices")
        lidar = robot.get("lidar_sensor_link_candidates")
        if not isinstance(names, dict) or not isinstance(indices, dict) or not isinstance(lidar, list):
            raise Isaac3DAssetError(f"asset contract robot {key!r} bindings are malformed")
        lidar_candidates = [
            item for item in lidar if isinstance(item, dict) and item.get("type_name") == "Xform"
        ]
        preferred = [
            item
            for item in lidar_candidates
            if "laser_frame" in str(item.get("name", "")).lower()
            or str(item.get("name", "")).lower() == "laser"
        ]
        selected_lidar = (preferred or lidar_candidates)
        if not selected_lidar:
            raise Isaac3DAssetError(f"asset contract robot {key!r} has no LiDAR Xform candidate")
        left_index, right_index = indices.get("left"), indices.get("right")
        if isinstance(left_index, bool) or not isinstance(left_index, int):
            raise Isaac3DAssetError(f"asset contract {key} left wheel index is invalid")
        if isinstance(right_index, bool) or not isinstance(right_index, int):
            raise Isaac3DAssetError(f"asset contract {key} right wheel index is invalid")
        bindings[key] = RobotBinding(
            key=key,
            default_prim=_required_string(robot, "default_prim", key),
            articulation_root_prim=_required_string(robot, "articulation_root_prim", key),
            base_body_name=_required_string(robot, "root_base_body_name", key),
            base_body_prim=_required_string(robot, "root_base_body_prim", key),
            lidar_body_prim=_required_string(selected_lidar[0], "path", f"{key}.lidar"),
            left_wheel_name=_required_string(names, "left", f"{key}.wheel_joint_names"),
            right_wheel_name=_required_string(names, "right", f"{key}.wheel_joint_names"),
            left_wheel_contract_index=left_index,
            right_wheel_contract_index=right_index,
        )
    return data, bindings


def runtime_relative_prim(spawn_root: str, default_prim: str, observed_prim: str) -> str:
    """Map an observed composed-stage prim below its default prim into a spawned namespace."""

    default = default_prim.rstrip("/")
    observed = observed_prim.rstrip("/")
    if observed != default and not observed.startswith(default + "/"):
        raise Isaac3DAssetError(
            f"observed prim {observed!r} is not at or below default prim {default!r}"
        )
    suffix = observed[len(default) :]
    return spawn_root.rstrip("/") + suffix


__all__ = [
    "ASSET_SCHEMA",
    "CANDIDATE_COUNT",
    "Isaac3DGoalConfig",
    "ROBOT_COUNT",
    "RobotBinding",
    "load_asset_contract",
    "require_output_outside_vendor",
    "runtime_relative_prim",
    "sha256_file",
]
