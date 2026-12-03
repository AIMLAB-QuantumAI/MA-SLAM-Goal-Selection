"""Controlled, reset-only integration with the verified vendor environment."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import math
import os
from pathlib import Path
import sys
import threading
from types import ModuleType

from .boundary import ResolvedVendorBoundary
from .observation_snapshot import (
    CandidateDecisionSnapshot,
    build_candidate_decision_snapshot,
)


class VendorRuntimeError(Exception):
    """Base class for controlled vendor runtime failures."""


class VendorRuntimeConfigError(VendorRuntimeError):
    """Raised when reset-only runtime configuration is invalid."""


class VendorImportConflictError(VendorRuntimeError):
    """Raised when vendor modules were loaded before the controlled scope."""


class VendorModuleOriginError(VendorRuntimeError):
    """Raised when a vendor module does not originate in the verified package."""


class VendorResetConstructionError(VendorRuntimeError):
    """Raised when controlled import, construction, or observation capture fails."""


@dataclass(frozen=True)
class VendorResetConfig:
    """Explicit inputs for one constructor-internal reset and observation capture."""

    boundary: ResolvedVendorBoundary
    map_pgm: Path
    map_yaml: Path
    spawns: tuple[tuple[float, float], ...]
    num_envs: int
    device: str
    cell: float
    expected_robot_count: int
    expected_candidate_count: int


@dataclass(frozen=True)
class VendorResetSnapshotResult:
    """Project-owned result that retains no external environment or module."""

    snapshot: CandidateDecisionSnapshot
    module_origins: tuple[tuple[str, str], ...]
    source_observation_shapes: tuple[tuple[str, tuple[int, ...]], ...]
    source_observation_dtypes: tuple[tuple[str, str], ...]
    source_observation_device: str
    cache_root: Path
    runs_root: Path


_RUNTIME_LOCK = threading.RLock()
_VENDOR_PACKAGE = "marl_explore"
_REQUIRED_LOADED_MODULES = (
    "marl_explore",
    "marl_explore.config",
    "marl_explore.env",
    "marl_explore.gridworld",
    "marl_explore.frontier",
    "marl_explore.planner",
    "marl_explore.sensing",
    "marl_explore.connected",
)
_PATCHED_CONFIG_NAMES = (
    "CACHE_DIR",
    "RUNS_DIR",
    "EVAL_MAP_PGM",
    "EVAL_MAP_YAML",
    "SPAWNS_WORLD",
)


def _is_vendor_module_name(name: str) -> bool:
    return name == _VENDOR_PACKAGE or name.startswith(f"{_VENDOR_PACKAGE}.")


def _same_or_descendant(candidate: Path, root: Path) -> bool:
    candidate_key = os.path.normcase(os.fspath(candidate))
    root_key = os.path.normcase(os.fspath(root))
    try:
        return os.path.commonpath((candidate_key, root_key)) == root_key
    except ValueError:
        return False


def _resolved_path(value: object, field: str) -> Path:
    if not isinstance(value, Path):
        raise VendorRuntimeConfigError(
            f"{field} must be an explicit pathlib.Path; received {value!r}"
        )
    try:
        return value.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise VendorRuntimeConfigError(
            f"{field} must resolve to an existing path: {value}"
        ) from exc


def _resolved_mutable_path(value: object, field: str) -> Path:
    if not isinstance(value, Path):
        raise VendorRuntimeConfigError(
            f"boundary mutable output {field} must be a pathlib.Path; received {value!r}"
        )
    try:
        return value.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise VendorRuntimeConfigError(
            f"could not normalize boundary mutable output {field}: {value}"
        ) from exc


def _validate_config(config: VendorResetConfig) -> tuple[Path, Path, Path, Path]:
    if not isinstance(config, VendorResetConfig):
        raise VendorRuntimeConfigError(
            f"config must be a VendorResetConfig; received {type(config).__name__}"
        )
    if not isinstance(config.boundary, ResolvedVendorBoundary):
        raise VendorRuntimeConfigError(
            "boundary must be a ResolvedVendorBoundary from the project-owned path guard"
        )
    for field, value in (
        ("num_envs", config.num_envs),
        ("expected_robot_count", config.expected_robot_count),
        ("expected_candidate_count", config.expected_candidate_count),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise VendorRuntimeConfigError(
                f"{field} must be an integer greater than or equal to 1; received {value!r}"
            )
    if isinstance(config.cell, bool) or not isinstance(config.cell, (int, float)):
        raise VendorRuntimeConfigError(
            f"cell must be a finite positive number; received {config.cell!r}"
        )
    if not math.isfinite(config.cell) or config.cell <= 0:
        raise VendorRuntimeConfigError(
            f"cell must be finite and positive; received {config.cell!r}"
        )
    if not isinstance(config.device, str) or not config.device.strip():
        raise VendorRuntimeConfigError(
            f"device must be a non-empty explicit string; received {config.device!r}"
        )

    environment_root = _resolved_path(
        config.boundary.environment_root,
        "boundary.environment_root",
    )
    if not environment_root.is_dir():
        raise VendorRuntimeConfigError(
            f"boundary.environment_root must be a directory: {environment_root}"
        )
    map_pgm = _resolved_path(config.map_pgm, "map_pgm")
    map_yaml = _resolved_path(config.map_yaml, "map_yaml")
    if not map_pgm.is_file():
        raise VendorRuntimeConfigError(f"map_pgm must be a regular file: {map_pgm}")
    if not map_yaml.is_file():
        raise VendorRuntimeConfigError(f"map_yaml must be a regular file: {map_yaml}")
    if map_pgm.suffix.lower() != ".pgm":
        raise VendorRuntimeConfigError(
            f"map_pgm must use the .pgm suffix: {map_pgm}"
        )
    if map_yaml.suffix.lower() not in (".yaml", ".yml"):
        raise VendorRuntimeConfigError(
            f"map_yaml must use the .yaml or .yml suffix: {map_yaml}"
        )
    for field, path in (("map_pgm", map_pgm), ("map_yaml", map_yaml)):
        if not _same_or_descendant(path, environment_root):
            raise VendorRuntimeConfigError(
                f"{field} must resolve beneath {environment_root}: {path}"
            )
    boundary_maps = tuple(path.resolve(strict=True) for path in config.boundary.map_inputs)
    if map_pgm not in boundary_maps:
        raise VendorRuntimeConfigError(
            f"map_pgm must already be present in boundary.map_inputs: {map_pgm}"
        )
    if map_yaml not in boundary_maps:
        raise VendorRuntimeConfigError(
            f"map_yaml must already be present in boundary.map_inputs: {map_yaml}"
        )

    if not isinstance(config.spawns, tuple):
        raise VendorRuntimeConfigError(
            f"spawns must be an immutable tuple; received {type(config.spawns).__name__}"
        )
    if len(config.spawns) != config.expected_robot_count:
        raise VendorRuntimeConfigError(
            "spawns must contain exactly expected_robot_count coordinate pairs; "
            f"received {len(config.spawns)} and {config.expected_robot_count}"
        )
    for robot, coordinate in enumerate(config.spawns):
        if not isinstance(coordinate, tuple) or len(coordinate) != 2:
            raise VendorRuntimeConfigError(
                f"spawns[{robot}] must be a two-coordinate tuple; received {coordinate!r}"
            )
        for axis, value in enumerate(coordinate):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise VendorRuntimeConfigError(
                    f"spawns[{robot}][{axis}] must be a finite number; received {value!r}"
                )
            if not math.isfinite(value):
                raise VendorRuntimeConfigError(
                    f"spawns[{robot}][{axis}] must be finite; received {value!r}"
                )

    cache_root = _resolved_mutable_path(
        config.boundary.mutable_outputs.cache,
        "cache",
    )
    runs_root = _resolved_mutable_path(
        config.boundary.mutable_outputs.runs,
        "runs",
    )
    for field, path in (("cache", cache_root), ("runs", runs_root)):
        if _same_or_descendant(path, environment_root):
            raise VendorRuntimeConfigError(
                f"mutable {field} root must remain outside {environment_root}: {path}"
            )
    return map_pgm, map_yaml, cache_root, runs_root


def _module_origin(module_name: str, module: ModuleType, expected_root: Path) -> Path:
    observed = getattr(module, "__file__", None)
    if not isinstance(observed, str) or not observed:
        raise VendorModuleOriginError(
            f"vendor module {module_name!r} has no concrete source origin; "
            f"observed={observed!r}, expected_root={expected_root}"
        )
    try:
        origin = Path(observed).resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise VendorModuleOriginError(
            f"could not normalize vendor module {module_name!r} origin; "
            f"observed={observed!r}, expected_root={expected_root}"
        ) from exc
    if not _same_or_descendant(origin, expected_root):
        raise VendorModuleOriginError(
            f"vendor module {module_name!r} origin is outside the verified package; "
            f"observed={origin}, expected_root={expected_root}"
        )
    return origin


def _validate_loaded_vendor_modules(
    expected_root: Path,
) -> tuple[tuple[str, str], ...]:
    loaded = sorted(
        (name, module)
        for name, module in sys.modules.items()
        if _is_vendor_module_name(name)
    )
    origins: list[tuple[str, str]] = []
    for name, module in loaded:
        if not isinstance(module, ModuleType):
            raise VendorModuleOriginError(
                f"vendor module {name!r} is not a concrete module; "
                f"observed={module!r}, expected_root={expected_root}"
            )
        origins.append((name, str(_module_origin(name, module, expected_root))))
    loaded_names = {name for name, _ in loaded}
    missing = sorted(set(_REQUIRED_LOADED_MODULES) - loaded_names)
    if missing:
        raise VendorModuleOriginError(
            "required vendor modules were not loaded from the verified package; "
            f"missing={missing}, expected_root={expected_root}"
        )
    if "marl_explore.env_skrl" in loaded_names:
        raise VendorModuleOriginError(
            "marl_explore.env_skrl must not be imported by reset-only integration"
        )
    return tuple(origins)


def _restore_marl_base(was_present: bool, original_value: str | None) -> None:
    if was_present:
        assert original_value is not None
        os.environ["MARL_BASE"] = original_value
    else:
        os.environ.pop("MARL_BASE", None)


def _verify_patched_config(
    module: ModuleType,
    *,
    map_pgm: Path,
    map_yaml: Path,
    cache_root: Path,
    runs_root: Path,
    spawns: tuple[tuple[float, float], ...],
    environment_root: Path,
) -> None:
    path_expectations = (
        ("CACHE_DIR", cache_root, True),
        ("RUNS_DIR", runs_root, True),
        ("EVAL_MAP_PGM", map_pgm, False),
        ("EVAL_MAP_YAML", map_yaml, False),
    )
    for name, expected, mutable in path_expectations:
        observed_value = getattr(module, name, None)
        try:
            observed = Path(os.fspath(observed_value)).resolve(strict=False)
        except (TypeError, OSError, RuntimeError) as exc:
            raise VendorRuntimeConfigError(
                f"patched vendor config {name} is not a valid path: {observed_value!r}"
            ) from exc
        if observed != expected:
            raise VendorRuntimeConfigError(
                f"patched vendor config {name} mismatch; observed={observed}, expected={expected}"
            )
        if mutable and _same_or_descendant(observed, environment_root):
            raise VendorRuntimeConfigError(
                f"patched mutable vendor config {name} enters {environment_root}: {observed}"
            )
    if getattr(module, "SPAWNS_WORLD", None) != spawns:
        raise VendorRuntimeConfigError(
            "patched vendor config SPAWNS_WORLD does not equal the explicit spawns"
        )


def capture_vendor_reset_snapshot(
    config: VendorResetConfig,
) -> VendorResetSnapshotResult:
    """Construct once, capture one post-construction observation, and clean up."""

    map_pgm, map_yaml, cache_root, runs_root = _validate_config(config)
    expected_module_root = config.boundary.marl_explore_root.resolve(strict=True)
    environment_root = config.boundary.environment_root.resolve(strict=True)

    with _RUNTIME_LOCK:
        preloaded = sorted(name for name in sys.modules if _is_vendor_module_name(name))
        if preloaded:
            raise VendorImportConflictError(
                "controlled vendor import requires no preloaded marl_explore modules; "
                f"found={preloaded}"
            )

        original_sys_path = list(sys.path)
        marl_base_present = "MARL_BASE" in os.environ
        original_marl_base = os.environ.get("MARL_BASE")
        original_dont_write_bytecode = sys.dont_write_bytecode
        vendor_config: ModuleType | None = None
        original_config_values: dict[str, object] = {}
        external_environment: object | None = None

        try:
            sys.dont_write_bytecode = True
            os.environ["MARL_BASE"] = str(config.boundary.rrt_marl_root)
            sys.path.insert(0, str(config.boundary.rrt_marl_root))
            importlib.invalidate_caches()
            try:
                try:
                    vendor_config = importlib.import_module("marl_explore.config")
                except Exception as exc:
                    raise VendorRuntimeConfigError(
                        "could not import marl_explore.config from the verified vendor path"
                    ) from exc
                _module_origin(
                    "marl_explore.config",
                    vendor_config,
                    expected_module_root,
                )
                for name in _PATCHED_CONFIG_NAMES:
                    if not hasattr(vendor_config, name):
                        raise VendorRuntimeConfigError(
                            f"marl_explore.config is missing required attribute {name}"
                        )
                    original_config_values[name] = getattr(vendor_config, name)

                vendor_config.CACHE_DIR = str(cache_root)
                vendor_config.RUNS_DIR = str(runs_root)
                vendor_config.EVAL_MAP_PGM = str(map_pgm)
                vendor_config.EVAL_MAP_YAML = str(map_yaml)
                vendor_config.SPAWNS_WORLD = config.spawns
                _verify_patched_config(
                    vendor_config,
                    map_pgm=map_pgm,
                    map_yaml=map_yaml,
                    cache_root=cache_root,
                    runs_root=runs_root,
                    spawns=config.spawns,
                    environment_root=environment_root,
                )

                try:
                    vendor_env = importlib.import_module("marl_explore.env")
                except Exception as exc:
                    raise VendorResetConstructionError(
                        "could not import marl_explore.env from the verified vendor path"
                    ) from exc
                module_origins = _validate_loaded_vendor_modules(expected_module_root)
                _verify_patched_config(
                    vendor_config,
                    map_pgm=map_pgm,
                    map_yaml=map_yaml,
                    cache_root=cache_root,
                    runs_root=runs_root,
                    spawns=config.spawns,
                    environment_root=environment_root,
                )
                environment_class = getattr(vendor_env, "ExploreMARLEnv", None)
                if not callable(environment_class):
                    raise VendorResetConstructionError(
                        "marl_explore.env must define callable ExploreMARLEnv"
                    )
                if getattr(environment_class, "__module__", None) != "marl_explore.env":
                    raise VendorModuleOriginError(
                        "ExploreMARLEnv must be defined by marl_explore.env; "
                        f"observed_module={getattr(environment_class, '__module__', None)!r}, "
                        f"expected_root={expected_module_root}"
                    )
            finally:
                sys.path[:] = original_sys_path
                _restore_marl_base(marl_base_present, original_marl_base)

            try:
                external_environment = environment_class(
                    num_envs=config.num_envs,
                    device=config.device,
                    cell=config.cell,
                    map_pgm=str(map_pgm),
                    map_yaml=str(map_yaml),
                    spawns=list(config.spawns),
                    fixed_map=True,
                )
            except VendorRuntimeError:
                raise
            except Exception as exc:
                raise VendorResetConstructionError(
                    "ExploreMARLEnv construction failed during the single reset lifecycle"
                ) from exc

            try:
                observation = external_environment.get_obs()
            except Exception as exc:
                raise VendorResetConstructionError(
                    "ExploreMARLEnv.get_obs() failed after reset-only construction"
                ) from exc
            snapshot = build_candidate_decision_snapshot(
                observation,
                expected_robot_count=config.expected_robot_count,
                expected_candidate_count=config.expected_candidate_count,
            )
            source_shapes = tuple(
                sorted((name, tuple(tensor.shape)) for name, tensor in observation.items())
            )
            source_dtypes = tuple(
                sorted((name, str(tensor.dtype)) for name, tensor in observation.items())
            )
            source_device = str(observation["cand"].device)
            return VendorResetSnapshotResult(
                snapshot=snapshot,
                module_origins=module_origins,
                source_observation_shapes=source_shapes,
                source_observation_dtypes=source_dtypes,
                source_observation_device=source_device,
                cache_root=cache_root,
                runs_root=runs_root,
            )
        finally:
            external_environment = None
            if vendor_config is not None:
                for name, value in original_config_values.items():
                    setattr(vendor_config, name, value)
            for module_name in list(sys.modules):
                if _is_vendor_module_name(module_name):
                    sys.modules.pop(module_name, None)
            sys.path[:] = original_sys_path
            _restore_marl_base(marl_base_present, original_marl_base)
            sys.dont_write_bytecode = original_dont_write_bytecode
            importlib.invalidate_caches()


__all__ = [
    "VendorImportConflictError",
    "VendorModuleOriginError",
    "VendorResetConfig",
    "VendorResetConstructionError",
    "VendorResetSnapshotResult",
    "VendorRuntimeConfigError",
    "VendorRuntimeError",
    "capture_vendor_reset_snapshot",
]
