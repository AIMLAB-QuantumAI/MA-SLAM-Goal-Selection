"""Persistent, storage-isolated session for the verified vendor environment."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import importlib
import os
from pathlib import Path
import sys
from types import ModuleType

import torch

from ...goal_assignment.matching_problem import DecodedExternalActions
from .observation_snapshot import (
    CandidateDecisionSnapshot,
    build_candidate_decision_snapshot,
)
from . import runtime_reset as _reset_runtime
from .runtime_reset import VendorResetConfig


class VendorSessionError(Exception):
    """Base class for persistent vendor-session failures."""


class VendorSessionConfigError(VendorSessionError):
    """Raised when session-specific configuration is invalid."""


class VendorSessionConflictError(VendorSessionError):
    """Raised when process-global vendor-session state conflicts."""


class VendorSessionStateError(VendorSessionError):
    """Raised when an operation is invalid for the current session state."""


class VendorActionValidationError(VendorSessionError):
    """Raised when decoded external actions are unsafe for this decision."""


class VendorStepExecutionError(VendorSessionError):
    """Raised when the external step itself raises."""


class VendorStepSchemaError(VendorSessionError):
    """Raised when an external step result violates the declared contract."""


class VendorSessionCleanupError(VendorSessionError):
    """Raised after best-effort cleanup leaves one or more failures."""


@dataclass(frozen=True)
class VendorSessionMetadata:
    """Immutable public metadata with no raw vendor object references."""

    module_origins: tuple[tuple[str, str], ...]
    cache_root: Path
    runs_root: Path
    batch_size: int
    robot_count: int
    candidate_count: int
    source_observation_device: str


@dataclass(frozen=True)
class VendorDecisionState:
    """One public, storage-isolated decision snapshot and generation ID."""

    decision_id: int
    snapshot: CandidateDecisionSnapshot

    def __post_init__(self) -> None:
        if isinstance(self.decision_id, bool) or not isinstance(self.decision_id, int):
            raise VendorSessionStateError(
                f"decision_id must be a non-negative integer; received {self.decision_id!r}"
            )
        if self.decision_id < 0:
            raise VendorSessionStateError(
                f"decision_id must be non-negative; received {self.decision_id}"
            )
        if not isinstance(self.snapshot, CandidateDecisionSnapshot):
            raise VendorSessionStateError(
                "snapshot must be a project-owned CandidateDecisionSnapshot; "
                f"received {type(self.snapshot).__name__}"
            )


@dataclass(frozen=True)
class VendorStepMetrics:
    """Storage-isolated metrics describing the consumed transition."""

    coverage: torch.Tensor
    delta_area: torch.Tensor
    distance: torch.Tensor
    collided: torch.Tensor
    frontiers_exist: torch.Tensor


@dataclass(frozen=True)
class VendorStepResult:
    """One validated transition and its next usable decision snapshot.

    Reward, done flags, and metrics describe ``consumed_decision_id``.  For an
    entry whose ``auto_reset_mask`` is true, ``next_decision`` is the vendor's
    post-auto-reset observation rather than an inaccessible terminal observation.
    """

    consumed_decision_id: int
    next_decision: VendorDecisionState
    reward: torch.Tensor
    terminated: torch.Tensor
    truncated: torch.Tensor
    auto_reset_mask: torch.Tensor
    metrics: VendorStepMetrics


# TASK-007 and TASK-008 intentionally share this exact process-global lock object.
_RUNTIME_LOCK = _reset_runtime._RUNTIME_LOCK
_SESSION_CONSTRUCTION_TOKEN = object()
_REGISTRY_POISON = object()
_ACTIVE_SESSION: VendorEnvironmentSession | object | None = None


def _format_indices(condition: torch.Tensor, *, limit: int = 16) -> list[object]:
    indices = torch.nonzero(condition, as_tuple=False)
    return indices[:limit].cpu().tolist()


def _clone_snapshot(snapshot: CandidateDecisionSnapshot) -> CandidateDecisionSnapshot:
    """Clone every field so no caller can mutate canonical validation state."""

    return CandidateDecisionSnapshot(
        pair_features=snapshot.pair_features.clone(),
        candidate_features=snapshot.candidate_features.clone(),
        candidate_slot_mask=snapshot.candidate_slot_mask.clone(),
        candidate_valid_mask=snapshot.candidate_valid_mask.clone(),
        map_features=snapshot.map_features.clone(),
        scalars=snapshot.scalars.clone(),
        robot_type=snapshot.robot_type.clone(),
        scan=snapshot.scan.clone(),
    )


def _require_tensor(
    value: object,
    *,
    field: str,
    shape: tuple[int, ...],
    dtype: torch.dtype | tuple[torch.dtype, ...],
    device: torch.device,
) -> torch.Tensor:
    if not isinstance(value, torch.Tensor):
        raise VendorStepSchemaError(
            f"{field} must be a torch.Tensor; received {type(value).__name__}"
        )
    if tuple(value.shape) != shape:
        raise VendorStepSchemaError(
            f"{field} shape must be {shape}; received {tuple(value.shape)}"
        )
    accepted = dtype if isinstance(dtype, tuple) else (dtype,)
    if value.dtype not in accepted:
        raise VendorStepSchemaError(
            f"{field} dtype must be one of {accepted}; received {value.dtype}"
        )
    if value.device != device:
        raise VendorStepSchemaError(
            f"{field} device must be {device}; received {value.device}"
        )
    return value


def _require_finite(field: str, tensor: torch.Tensor) -> None:
    invalid = ~torch.isfinite(tensor)
    if bool(invalid.any()):
        raise VendorStepSchemaError(
            f"{field} must contain only finite values; offending indices "
            f"{_format_indices(invalid)}"
        )


def _restore_process_state(
    original_sys_path: list[str],
    marl_base_present: bool,
    original_marl_base: str | None,
    original_bytecode: bool,
) -> list[str]:
    errors: list[str] = []
    try:
        sys.path[:] = original_sys_path
    except Exception as exc:
        errors.append(f"sys.path restoration failed: {type(exc).__name__}: {exc}")
    try:
        _reset_runtime._restore_marl_base(marl_base_present, original_marl_base)
    except Exception as exc:
        errors.append(f"MARL_BASE restoration failed: {type(exc).__name__}: {exc}")
    try:
        sys.dont_write_bytecode = original_bytecode
    except Exception as exc:
        errors.append(
            f"bytecode-state restoration failed: {type(exc).__name__}: {exc}"
        )
    if sys.path != original_sys_path:
        errors.append("sys.path does not equal its exact pre-open value")
    if ("MARL_BASE" in os.environ) != marl_base_present:
        errors.append("MARL_BASE presence does not equal its pre-open state")
    elif os.environ.get("MARL_BASE") != original_marl_base:
        errors.append("MARL_BASE value does not equal its pre-open value")
    if sys.dont_write_bytecode != original_bytecode:
        errors.append("sys.dont_write_bytecode does not equal its pre-open value")
    return errors


def _remove_vendor_modules() -> list[str]:
    errors: list[str] = []
    for module_name in list(sys.modules):
        if _reset_runtime._is_vendor_module_name(module_name):
            try:
                sys.modules.pop(module_name, None)
            except Exception as exc:
                errors.append(
                    f"could not remove {module_name}: {type(exc).__name__}: {exc}"
                )
    remaining = sorted(
        name for name in sys.modules if _reset_runtime._is_vendor_module_name(name)
    )
    if remaining:
        errors.append(f"vendor modules remain loaded: {remaining}")
    return errors


def _restore_config_values(
    vendor_config: ModuleType | None,
    original_values: Mapping[str, object],
) -> list[str]:
    errors: list[str] = []
    if vendor_config is None:
        return errors
    for name, value in original_values.items():
        try:
            setattr(vendor_config, name, value)
        except Exception as exc:
            errors.append(
                f"could not restore marl_explore.config.{name}: "
                f"{type(exc).__name__}: {exc}"
            )
    return errors


class VendorEnvironmentSession:
    """One persistent direct-vendor environment with fail-closed transitions."""

    def __init__(
        self,
        *,
        _token: object,
        config: VendorResetConfig,
        external_environment: object,
        vendor_config: ModuleType,
        original_config_values: dict[str, object],
        metadata: VendorSessionMetadata,
        internal_snapshot: CandidateDecisionSnapshot,
        original_sys_path: list[str],
        marl_base_present: bool,
        original_marl_base: str | None,
        original_bytecode: bool,
    ) -> None:
        if _token is not _SESSION_CONSTRUCTION_TOKEN:
            raise VendorSessionStateError(
                "VendorEnvironmentSession must be created by "
                "open_vendor_environment_session(config)"
            )
        self._config = config
        self._external_environment = external_environment
        self._vendor_config = vendor_config
        self._original_config_values = dict(original_config_values)
        self._metadata = metadata
        self._internal_snapshot: CandidateDecisionSnapshot | None = internal_snapshot
        self._decision_id = 0
        self._state = "open"
        self._original_sys_path = list(original_sys_path)
        self._marl_base_present = marl_base_present
        self._original_marl_base = original_marl_base
        self._original_bytecode = original_bytecode

    @property
    def metadata(self) -> VendorSessionMetadata:
        """Return immutable project-owned metadata; safe after close."""

        return self._metadata

    def _require_open(self) -> CandidateDecisionSnapshot:
        if self._state != "open" or self._internal_snapshot is None:
            raise VendorSessionStateError(
                f"vendor session is not open; current state={self._state!r}"
            )
        if _ACTIVE_SESSION is not self:
            raise VendorSessionConflictError(
                "vendor session is not the registered active process session"
            )
        return self._internal_snapshot

    @property
    def current_decision(self) -> VendorDecisionState:
        """Return a fresh copy that cannot mutate internal action-validation state."""

        with _RUNTIME_LOCK:
            snapshot = self._require_open()
            return VendorDecisionState(
                decision_id=self._decision_id,
                snapshot=_clone_snapshot(snapshot),
            )

    def _validate_decision_id(self, decision_id: int) -> None:
        if isinstance(decision_id, bool) or not isinstance(decision_id, int):
            raise VendorSessionStateError(
                f"decision_id must be an integer; received {decision_id!r}"
            )
        if decision_id < 0:
            raise VendorSessionStateError(
                f"decision_id must be non-negative; received {decision_id}"
            )
        if decision_id < self._decision_id:
            raise VendorSessionStateError(
                f"stale or consumed decision_id {decision_id}; current is {self._decision_id}"
            )
        if decision_id > self._decision_id:
            raise VendorSessionStateError(
                f"future decision_id {decision_id}; current is {self._decision_id}"
            )

    def _validated_vendor_actions(
        self,
        decoded_actions: DecodedExternalActions,
        snapshot: CandidateDecisionSnapshot,
    ) -> torch.Tensor:
        if not isinstance(decoded_actions, DecodedExternalActions):
            raise VendorActionValidationError(
                "decoded_actions must be a TASK-005 DecodedExternalActions; "
                f"received {type(decoded_actions).__name__}"
            )
        actions = decoded_actions.actions
        idle_mask = decoded_actions.idle_mask
        if not isinstance(actions, torch.Tensor):
            raise VendorActionValidationError(
                f"decoded_actions.actions must be a torch.Tensor; received {type(actions).__name__}"
            )
        if not isinstance(idle_mask, torch.Tensor):
            raise VendorActionValidationError(
                "decoded_actions.idle_mask must be a torch.Tensor; "
                f"received {type(idle_mask).__name__}"
            )
        expected_shape = (snapshot.batch_size, snapshot.robot_count)
        if tuple(actions.shape) != expected_shape:
            raise VendorActionValidationError(
                f"actions shape must be {expected_shape}; received {tuple(actions.shape)}"
            )
        if tuple(idle_mask.shape) != expected_shape:
            raise VendorActionValidationError(
                f"idle_mask shape must be {expected_shape}; received {tuple(idle_mask.shape)}"
            )
        if actions.dtype != torch.int64:
            raise VendorActionValidationError(
                f"actions dtype must be torch.int64; received {actions.dtype}"
            )
        if idle_mask.dtype != torch.bool:
            raise VendorActionValidationError(
                f"idle_mask dtype must be torch.bool; received {idle_mask.dtype}"
            )
        if actions.device != snapshot.device:
            raise VendorActionValidationError(
                f"actions device must be {snapshot.device}; received {actions.device}"
            )
        if idle_mask.device != snapshot.device:
            raise VendorActionValidationError(
                f"idle_mask device must be {snapshot.device}; received {idle_mask.device}"
            )

        candidate_count = snapshot.candidate_count
        out_of_range = (actions < 0) | (actions > candidate_count)
        if bool(out_of_range.any()):
            raise VendorActionValidationError(
                f"actions must be in [0, {candidate_count}]; offending (batch, robot) "
                f"indices {_format_indices(out_of_range)}"
            )
        expected_idle = actions == candidate_count
        idle_mismatch = idle_mask != expected_idle
        if bool(idle_mismatch.any()):
            raise VendorActionValidationError(
                "idle_mask must equal actions == K exactly; offending (batch, robot) "
                f"indices {_format_indices(idle_mismatch)}"
            )

        real = ~expected_idle
        candidate_indices = actions.clamp(max=candidate_count - 1)
        feasible = snapshot.candidate_valid_mask.gather(
            2, candidate_indices.unsqueeze(2)
        ).squeeze(2)
        invalid_real = real & ~feasible
        if bool(invalid_real.any()):
            raise VendorActionValidationError(
                "real actions must be feasible in the internal canonical decision "
                "snapshot; offending (batch, robot) indices "
                f"{_format_indices(invalid_real)}"
            )

        robots = snapshot.robot_count
        duplicate_real = (
            (actions.unsqueeze(2) == actions.unsqueeze(1))
            & real.unsqueeze(2)
            & real.unsqueeze(1)
            & torch.triu(
                torch.ones(
                    (robots, robots),
                    dtype=torch.bool,
                    device=actions.device,
                ),
                diagonal=1,
            ).unsqueeze(0)
        )
        if bool(duplicate_real.any()):
            raise VendorActionValidationError(
                "non-IDLE real candidate actions must be unique within each "
                "environment; offending (batch, first_robot, second_robot) indices "
                f"{_format_indices(duplicate_real)}"
            )
        return actions.clone()

    def _validate_step_result(
        self,
        returned: object,
        snapshot: CandidateDecisionSnapshot,
    ) -> tuple[
        CandidateDecisionSnapshot,
        torch.Tensor,
        torch.Tensor,
        torch.Tensor,
        torch.Tensor,
        VendorStepMetrics,
    ]:
        if not isinstance(returned, (tuple, list)) or len(returned) != 5:
            raise VendorStepSchemaError(
                "external step must return exactly five values: observation, reward, "
                "terminated, truncated, info"
            )
        observation, reward_value, terminated_value, truncated_value, info_value = returned
        environments = snapshot.batch_size
        robots = snapshot.robot_count
        device = snapshot.device

        reward = _require_tensor(
            reward_value,
            field="reward",
            shape=(environments, robots),
            dtype=(torch.float32, torch.float64),
            device=device,
        )
        _require_finite("reward", reward)
        terminated = _require_tensor(
            terminated_value,
            field="terminated",
            shape=(environments,),
            dtype=torch.bool,
            device=device,
        )
        truncated = _require_tensor(
            truncated_value,
            field="truncated",
            shape=(environments,),
            dtype=torch.bool,
            device=device,
        )
        if not isinstance(info_value, Mapping):
            raise VendorStepSchemaError(
                f"info must be a mapping; received {type(info_value).__name__}"
            )
        required_info = {
            "coverage",
            "delta_area",
            "dist",
            "collided",
            "frontiers_exist",
        }
        actual_info = set(info_value.keys())
        missing = required_info - actual_info
        extra = actual_info - required_info
        if missing or extra:
            raise VendorStepSchemaError(
                "info keys must be exactly coverage, delta_area, dist, collided, "
                f"frontiers_exist; missing={sorted(missing, key=str)!r}, "
                f"extra={sorted(extra, key=str)!r}"
            )

        coverage = _require_tensor(
            info_value["coverage"],
            field="info.coverage",
            shape=(environments,),
            dtype=reward.dtype,
            device=device,
        )
        delta_area = _require_tensor(
            info_value["delta_area"],
            field="info.delta_area",
            shape=(environments,),
            dtype=reward.dtype,
            device=device,
        )
        distance = _require_tensor(
            info_value["dist"],
            field="info.dist",
            shape=(environments, robots),
            dtype=reward.dtype,
            device=device,
        )
        collided = _require_tensor(
            info_value["collided"],
            field="info.collided",
            shape=(environments, robots),
            dtype=torch.bool,
            device=device,
        )
        frontiers_exist = _require_tensor(
            info_value["frontiers_exist"],
            field="info.frontiers_exist",
            shape=(environments,),
            dtype=torch.bool,
            device=device,
        )
        for field, tensor in (
            ("info.coverage", coverage),
            ("info.delta_area", delta_area),
            ("info.dist", distance),
        ):
            _require_finite(field, tensor)
        invalid_coverage = (coverage < 0) | (coverage > 1)
        if bool(invalid_coverage.any()):
            raise VendorStepSchemaError(
                "info.coverage must be in [0, 1]; offending batch indices "
                f"{_format_indices(invalid_coverage)}"
            )
        negative_delta = delta_area < 0
        if bool(negative_delta.any()):
            raise VendorStepSchemaError(
                "info.delta_area must be non-negative; offending batch indices "
                f"{_format_indices(negative_delta)}"
            )
        negative_distance = distance < 0
        if bool(negative_distance.any()):
            raise VendorStepSchemaError(
                "info.dist must be non-negative; offending (batch, robot) indices "
                f"{_format_indices(negative_distance)}"
            )

        try:
            next_snapshot = build_candidate_decision_snapshot(
                observation,
                expected_robot_count=snapshot.robot_count,
                expected_candidate_count=snapshot.candidate_count,
            )
        except Exception as exc:
            raise VendorStepSchemaError(
                "external step observation failed the TASK-006 snapshot contract"
            ) from exc
        if next_snapshot.device != snapshot.device:
            raise VendorStepSchemaError(
                f"next observation device changed from {snapshot.device} to "
                f"{next_snapshot.device}"
            )
        if next_snapshot.dtype != snapshot.dtype:
            raise VendorStepSchemaError(
                f"next observation dtype changed from {snapshot.dtype} to "
                f"{next_snapshot.dtype}"
            )

        reward_copy = reward.clone()
        terminated_copy = terminated.clone()
        truncated_copy = truncated.clone()
        auto_reset_mask = (terminated_copy | truncated_copy).clone()
        metrics = VendorStepMetrics(
            coverage=coverage.clone(),
            delta_area=delta_area.clone(),
            distance=distance.clone(),
            collided=collided.clone(),
            frontiers_exist=frontiers_exist.clone(),
        )
        return (
            next_snapshot,
            reward_copy,
            terminated_copy,
            truncated_copy,
            auto_reset_mask,
            metrics,
        )

    def _close_after_step_failure(self, error: VendorSessionError) -> None:
        self._state = "broken"
        try:
            self.close()
        except VendorSessionCleanupError as cleanup_error:
            raise VendorSessionCleanupError(
                f"{error}; cleanup also failed: {cleanup_error}"
            ) from error

    def step(
        self,
        *,
        decision_id: int,
        decoded_actions: DecodedExternalActions,
    ) -> VendorStepResult:
        """Consume exactly the current decision and return one isolated transition."""

        with _RUNTIME_LOCK:
            snapshot = self._require_open()
            self._validate_decision_id(decision_id)
            vendor_actions = self._validated_vendor_actions(decoded_actions, snapshot)
            try:
                with torch.no_grad():
                    returned = self._external_environment.step(vendor_actions)
            except Exception as cause:
                error = VendorStepExecutionError(
                    f"external step raised while consuming decision_id {decision_id}"
                )
                self._close_after_step_failure(error)
                raise error from cause

            try:
                with torch.no_grad():
                    (
                        next_internal,
                        reward,
                        terminated,
                        truncated,
                        auto_reset_mask,
                        metrics,
                    ) = self._validate_step_result(returned, snapshot)
                    next_public = _clone_snapshot(next_internal)
            except VendorStepSchemaError as error:
                self._close_after_step_failure(error)
                raise
            except Exception as cause:
                error = VendorStepSchemaError(
                    "unexpected failure while validating the external step result"
                )
                self._close_after_step_failure(error)
                raise error from cause

            consumed = self._decision_id
            next_id = consumed + 1
            self._internal_snapshot = next_internal
            self._decision_id = next_id
            return VendorStepResult(
                consumed_decision_id=consumed,
                next_decision=VendorDecisionState(
                    decision_id=next_id,
                    snapshot=next_public,
                ),
                reward=reward,
                terminated=terminated,
                truncated=truncated,
                auto_reset_mask=auto_reset_mask,
                metrics=metrics,
            )

    def close(self) -> None:
        """Idempotently discard vendor state and restore exact process state."""

        global _ACTIVE_SESSION
        with _RUNTIME_LOCK:
            if self._state == "closed":
                return
            errors: list[str] = []
            self._external_environment = None
            errors.extend(
                _restore_config_values(
                    self._vendor_config,
                    self._original_config_values,
                )
            )
            errors.extend(_remove_vendor_modules())
            errors.extend(
                _restore_process_state(
                    self._original_sys_path,
                    self._marl_base_present,
                    self._original_marl_base,
                    self._original_bytecode,
                )
            )
            try:
                importlib.invalidate_caches()
            except Exception as exc:
                errors.append(
                    f"import-cache invalidation failed: {type(exc).__name__}: {exc}"
                )
            if _ACTIVE_SESSION is self:
                _ACTIVE_SESSION = None
            else:
                errors.append(
                    "active-session registry did not reference the closing session"
                )
                _ACTIVE_SESSION = _REGISTRY_POISON
            self._internal_snapshot = None
            self._vendor_config = None
            self._original_config_values.clear()
            self._state = "closed"
            if errors:
                _ACTIVE_SESSION = _REGISTRY_POISON
                raise VendorSessionCleanupError(
                    "vendor session cleanup was incomplete: " + "; ".join(errors)
                )

    def __enter__(self) -> VendorEnvironmentSession:
        with _RUNTIME_LOCK:
            self._require_open()
            return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool:
        self.close()
        return False


def _cleanup_failed_open(
    *,
    vendor_config: ModuleType | None,
    original_config_values: Mapping[str, object],
    original_sys_path: list[str],
    marl_base_present: bool,
    original_marl_base: str | None,
    original_bytecode: bool,
) -> None:
    global _ACTIVE_SESSION
    errors: list[str] = []
    errors.extend(_restore_config_values(vendor_config, original_config_values))
    errors.extend(_remove_vendor_modules())
    errors.extend(
        _restore_process_state(
            original_sys_path,
            marl_base_present,
            original_marl_base,
            original_bytecode,
        )
    )
    try:
        importlib.invalidate_caches()
    except Exception as exc:
        errors.append(f"import-cache invalidation failed: {type(exc).__name__}: {exc}")
    if _ACTIVE_SESSION is not None:
        errors.append("active-session registry changed during failed open")
    if errors:
        _ACTIVE_SESSION = _REGISTRY_POISON
        raise VendorSessionCleanupError(
            "failed-open cleanup was incomplete: " + "; ".join(errors)
        )


def open_vendor_environment_session(
    config: VendorResetConfig,
) -> VendorEnvironmentSession:
    """Open the sole persistent vendor session for this process."""

    global _ACTIVE_SESSION
    map_pgm, map_yaml, cache_root, runs_root = _reset_runtime._validate_config(config)
    expected_module_root = config.boundary.marl_explore_root.resolve(strict=True)
    environment_root = config.boundary.environment_root.resolve(strict=True)

    with _RUNTIME_LOCK:
        if _ACTIVE_SESSION is not None:
            raise VendorSessionConflictError(
                "only one persistent vendor session may be active per process"
            )
        preloaded = sorted(
            name for name in sys.modules if _reset_runtime._is_vendor_module_name(name)
        )
        if preloaded:
            raise VendorSessionConflictError(
                "session open requires no preloaded marl_explore modules; "
                f"found={preloaded}"
            )

        original_sys_path = list(sys.path)
        marl_base_present = "MARL_BASE" in os.environ
        original_marl_base = os.environ.get("MARL_BASE")
        original_bytecode = sys.dont_write_bytecode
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
                    raise _reset_runtime.VendorRuntimeConfigError(
                        "could not import marl_explore.config from the verified vendor path"
                    ) from exc
                _reset_runtime._module_origin(
                    "marl_explore.config",
                    vendor_config,
                    expected_module_root,
                )
                for name in _reset_runtime._PATCHED_CONFIG_NAMES:
                    if not hasattr(vendor_config, name):
                        raise _reset_runtime.VendorRuntimeConfigError(
                            f"marl_explore.config is missing required attribute {name}"
                        )
                    original_config_values[name] = getattr(vendor_config, name)
                vendor_config.CACHE_DIR = str(cache_root)
                vendor_config.RUNS_DIR = str(runs_root)
                vendor_config.EVAL_MAP_PGM = str(map_pgm)
                vendor_config.EVAL_MAP_YAML = str(map_yaml)
                vendor_config.SPAWNS_WORLD = config.spawns
                _reset_runtime._verify_patched_config(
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
                    raise _reset_runtime.VendorResetConstructionError(
                        "could not import marl_explore.env from the verified vendor path"
                    ) from exc
                module_origins = _reset_runtime._validate_loaded_vendor_modules(
                    expected_module_root
                )
                _reset_runtime._verify_patched_config(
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
                    raise _reset_runtime.VendorResetConstructionError(
                        "marl_explore.env must define callable ExploreMARLEnv"
                    )
                if getattr(environment_class, "__module__", None) != "marl_explore.env":
                    raise _reset_runtime.VendorModuleOriginError(
                        "ExploreMARLEnv must be defined by marl_explore.env; "
                        f"observed_module={getattr(environment_class, '__module__', None)!r}, "
                        f"expected_root={expected_module_root}"
                    )
            finally:
                sys.path[:] = original_sys_path
                _reset_runtime._restore_marl_base(
                    marl_base_present,
                    original_marl_base,
                )

            _reset_runtime._verify_patched_config(
                vendor_config,
                map_pgm=map_pgm,
                map_yaml=map_yaml,
                cache_root=cache_root,
                runs_root=runs_root,
                spawns=config.spawns,
                environment_root=environment_root,
            )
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
            except Exception as exc:
                raise _reset_runtime.VendorResetConstructionError(
                    "ExploreMARLEnv construction failed during session open"
                ) from exc
            try:
                observation = external_environment.get_obs()
            except Exception as exc:
                raise _reset_runtime.VendorResetConstructionError(
                    "ExploreMARLEnv.get_obs() failed during session open"
                ) from exc
            internal_snapshot = build_candidate_decision_snapshot(
                observation,
                expected_robot_count=config.expected_robot_count,
                expected_candidate_count=config.expected_candidate_count,
            )
            metadata = VendorSessionMetadata(
                module_origins=tuple(sorted(module_origins)),
                cache_root=cache_root,
                runs_root=runs_root,
                batch_size=internal_snapshot.batch_size,
                robot_count=internal_snapshot.robot_count,
                candidate_count=internal_snapshot.candidate_count,
                source_observation_device=str(observation["cand"].device),
            )
            session = VendorEnvironmentSession(
                _token=_SESSION_CONSTRUCTION_TOKEN,
                config=config,
                external_environment=external_environment,
                vendor_config=vendor_config,
                original_config_values=original_config_values,
                metadata=metadata,
                internal_snapshot=internal_snapshot,
                original_sys_path=original_sys_path,
                marl_base_present=marl_base_present,
                original_marl_base=original_marl_base,
                original_bytecode=original_bytecode,
            )
            _ACTIVE_SESSION = session
            return session
        except BaseException as original_error:
            external_environment = None
            try:
                _cleanup_failed_open(
                    vendor_config=vendor_config,
                    original_config_values=original_config_values,
                    original_sys_path=original_sys_path,
                    marl_base_present=marl_base_present,
                    original_marl_base=original_marl_base,
                    original_bytecode=original_bytecode,
                )
            except VendorSessionCleanupError as cleanup_error:
                raise cleanup_error from original_error
            raise


__all__ = [
    "VendorActionValidationError",
    "VendorDecisionState",
    "VendorEnvironmentSession",
    "VendorSessionCleanupError",
    "VendorSessionConfigError",
    "VendorSessionConflictError",
    "VendorSessionError",
    "VendorSessionMetadata",
    "VendorSessionStateError",
    "VendorStepExecutionError",
    "VendorStepMetrics",
    "VendorStepResult",
    "VendorStepSchemaError",
    "open_vendor_environment_session",
]
