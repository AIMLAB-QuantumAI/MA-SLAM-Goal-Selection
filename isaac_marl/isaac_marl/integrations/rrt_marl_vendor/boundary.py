"""Resolve and validate an immutable external-environment boundary."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import NoReturn, TypeAlias


PathInput: TypeAlias = str | os.PathLike[str]


class VendorBoundaryError(Exception):
    """Base error for the project-owned external boundary."""


class VendorLayoutError(VendorBoundaryError):
    """Raised when the expected external source layout is unavailable."""


class UnsafeMutablePathError(VendorBoundaryError):
    """Raised when a mutable destination enters the immutable external tree."""


class VendorRuntimeUnavailableError(VendorBoundaryError):
    """Raised when disabled external runtime construction is requested."""


@dataclass(frozen=True)
class MutableOutputRoots:
    """Explicit project-owned destinations; validation never creates them."""

    cache: PathInput
    runs: PathInput
    checkpoints: PathInput
    results: PathInput
    plots: PathInput
    temporary: PathInput

    def items(self) -> tuple[tuple[str, PathInput], ...]:
        """Return mutable destinations in a stable semantic order."""

        return (
            ("cache", self.cache),
            ("runs", self.runs),
            ("checkpoints", self.checkpoints),
            ("results", self.results),
            ("plots", self.plots),
            ("temporary", self.temporary),
        )


@dataclass(frozen=True)
class ResolvedVendorBoundary:
    """Absolute, normalized paths for a validated external boundary."""

    repository_root: Path
    environment_root: Path
    rrt_marl_root: Path
    marl_explore_root: Path
    map_inputs: tuple[Path, ...]
    mutable_outputs: MutableOutputRoots


_REQUIRED_SOURCE_FILES = (
    Path("rrt_marl/marl_explore/__init__.py"),
    Path("rrt_marl/marl_explore/config.py"),
    Path("rrt_marl/marl_explore/env.py"),
    Path("rrt_marl/marl_explore/frontier.py"),
    Path("rrt_marl/marl_explore/planner.py"),
    Path("rrt_marl/marl_explore/sensing.py"),
)


def _normalize_path(value: PathInput, base: Path, description: str) -> Path:
    """Resolve an explicit path against an explicit base without creating it."""

    try:
        path = Path(os.fspath(value))
    except TypeError as exc:
        raise VendorLayoutError(f"{description} is not path-like: {value!r}") from exc
    if not path.is_absolute():
        path = base / path
    try:
        return path.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise VendorLayoutError(f"Could not normalize {description}: {path}") from exc


def _normalize_repository_root(value: PathInput) -> Path:
    """Normalize an explicitly absolute repository root without consulting CWD."""

    try:
        path = Path(os.fspath(value))
    except TypeError as exc:
        raise VendorLayoutError(f"Repository root is not path-like: {value!r}") from exc
    if not path.is_absolute():
        raise VendorLayoutError(
            f"Repository root must be supplied as an absolute path: {path}"
        )
    try:
        return path.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise VendorLayoutError(f"Could not normalize repository root: {path}") from exc


def _same_or_descendant(candidate: Path, root: Path) -> bool:
    """Return whether normalized candidate equals or descends from normalized root."""

    candidate_key = os.path.normcase(os.fspath(candidate))
    root_key = os.path.normcase(os.fspath(root))
    try:
        return os.path.commonpath((candidate_key, root_key)) == root_key
    except ValueError:
        return False


@dataclass(frozen=True)
class VendorAdapterConfig:
    """Explicit inputs required to resolve the external boundary."""

    repository_root: PathInput
    environment_root: PathInput
    mutable_outputs: MutableOutputRoots
    map_inputs: tuple[PathInput, ...] = ()

    def resolve_and_validate(self) -> ResolvedVendorBoundary:
        """Resolve inputs, validate source layout, and reject unsafe outputs."""

        repository_root = _normalize_repository_root(self.repository_root)
        if not repository_root.exists() or not repository_root.is_dir():
            raise VendorLayoutError(
                f"Repository root must be an existing directory: {repository_root}"
            )

        environment_root = _normalize_path(
            self.environment_root,
            repository_root,
            "external environment root",
        )
        if not environment_root.exists() or not environment_root.is_dir():
            raise VendorLayoutError(
                "External environment root must be an existing directory: "
                f"{environment_root}"
            )

        rrt_marl_root = (environment_root / "rrt_marl").resolve(strict=False)
        marl_explore_root = (rrt_marl_root / "marl_explore").resolve(strict=False)
        if not rrt_marl_root.is_dir():
            raise VendorLayoutError(f"Missing external rrt_marl directory: {rrt_marl_root}")
        if not marl_explore_root.is_dir():
            raise VendorLayoutError(
                f"Missing external marl_explore package directory: {marl_explore_root}"
            )
        for relative_path in _REQUIRED_SOURCE_FILES:
            required_path = (environment_root / relative_path).resolve(strict=False)
            if not required_path.is_file():
                raise VendorLayoutError(
                    f"Missing required external source file: {required_path}"
                )

        resolved_maps: list[Path] = []
        for index, map_input in enumerate(self.map_inputs):
            resolved_map = _normalize_path(
                map_input,
                repository_root,
                f"map input {index}",
            )
            if not resolved_map.exists() or not resolved_map.is_file():
                raise VendorLayoutError(
                    f"Map input must be an existing regular file: {resolved_map}"
                )
            if not _same_or_descendant(resolved_map, environment_root):
                raise VendorLayoutError(
                    "Map input must resolve beneath the external environment root: "
                    f"{resolved_map}"
                )
            resolved_maps.append(resolved_map)

        mutable_values: dict[str, Path] = {}
        for semantic_name, mutable_path in self.mutable_outputs.items():
            resolved_mutable = _normalize_path(
                mutable_path,
                repository_root,
                f"mutable output root '{semantic_name}'",
            )
            if _same_or_descendant(resolved_mutable, environment_root):
                raise UnsafeMutablePathError(
                    f"Mutable output root '{semantic_name}' must remain outside "
                    f"{environment_root}: {resolved_mutable}"
                )
            mutable_values[semantic_name] = resolved_mutable

        return ResolvedVendorBoundary(
            repository_root=repository_root,
            environment_root=environment_root,
            rrt_marl_root=rrt_marl_root,
            marl_explore_root=marl_explore_root,
            map_inputs=tuple(resolved_maps),
            mutable_outputs=MutableOutputRoots(**mutable_values),
        )


class RRTMARLVendorAdapter:
    """Non-operational adapter that owns only the validated path boundary."""

    def __init__(self, config: VendorAdapterConfig) -> None:
        self._boundary = config.resolve_and_validate()

    @property
    def boundary(self) -> ResolvedVendorBoundary:
        """Return the validated immutable boundary."""

        return self._boundary

    def construct_environment(self) -> NoReturn:
        """Fail because external runtime construction is not authorized yet."""

        raise VendorRuntimeUnavailableError(
            "External environment import and construction are intentionally not "
            "implemented in TASK-003."
        )
