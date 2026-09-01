"""OWNER: SCRIBE — contract-C4 run telemetry writer (SYNC-0).

:class:`RunWriter` owns one run directory

    ``<base_dir>/runs/active_exploration_3d/<exp>/<RUN_ID>/``

and writes the three C4 artifacts into it:

- ``run_manifest.json`` — write-once (refuses to overwrite an existing manifest).
- ``metrics.jsonl``     — append-only, one JSON object per line.
- ``episodes.jsonl``    — append-only, one JSON object per line.

plus ``frames/`` and ``checkpoints/`` subdirs (created lazily, owned by the caller).

Hard rule (C4): a writer must **fail before writing** if its resolved output path lies inside
the vendor tree ``environment/**``. :class:`RunWriter` enforces this in ``__init__`` (before any
directory is created), and independently before every write, with two layers:

- **Vendor-tree containment** — the resolved run directory must not lie inside the repository's
  real ``environment/`` tree. Components are compared with Windows normalization (trailing dots
  and spaces stripped, case-insensitive) so ``environment.`` / ``ENVIRONMENT `` cannot alias past
  the check, and the comparison is scoped to the actual vendor root so an unrelated directory
  named ``environment`` elsewhere on disk is not rejected.
- **Segment validation** — ``exp`` and ``run_id`` must be simple path segments: no separators,
  no drive/colon, no ``..``, no leading/trailing space or trailing dot, and they may not name the
  vendor directory. This blocks drive-relative escapes (``D:evil``) and vendor-name injection.

Every record is validated against :mod:`.schema` before it is written, so downstream figure /
evaluation code can rely on the on-disk schema. All JSON is emitted with ``ensure_ascii=True`` so
the files (and any incidental stdout) stay ASCII — the console here is cp949 (see CLAUDE.md).

This module is **stdlib-only** at import time (no torch, no Isaac); the contract-version default
is imported lazily from :mod:`..contracts` only when a manifest is built without one.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Mapping, Optional

from .schema import (
    validate_episode_record,
    validate_manifest,
    validate_metric_record,
)

__all__ = [
    "TelemetryPathError",
    "RUNS_SUBDIR",
    "VENDOR_DIR_NAME",
    "RunWriter",
    "make_manifest",
    "make_run_id",
    "sha256_of_file",
    "sha256_of_bytes",
    "current_git_sha",
]


# The C4 run-tree prefix, relative to base_dir.
RUNS_SUBDIR: tuple[str, ...] = ("runs", "active_exploration_3d")

# Any resolved output path with a component of this name (case-insensitive) is refused.
VENDOR_DIR_NAME: str = "environment"


class TelemetryPathError(RuntimeError):
    """Raised when a telemetry output path resolves under the read-only vendor tree."""


# --------------------------------------------------------------------------- #
# Path guard                                                                    #
# --------------------------------------------------------------------------- #
# exp / run_id must be simple, filesystem-safe path segments. First char is
# alnum or underscore; the rest may add '.', '-'. Leading '.'/'-'/space and any
# separator/colon are rejected (so is a trailing dot/space — see _validate_segment).
_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]*$")


def _repo_vendor_root() -> Optional[Path]:
    """Locate the repository's real ``environment/`` vendor tree, or ``None`` if not found.

    Walks up from this module looking for an ancestor that contains **both** an ``environment/``
    directory and the ``isaac_marl/`` package (the repo-root signature). Returns the resolved
    vendor path. When the package is installed outside the repo there is no vendor tree to protect
    and this returns ``None`` (the guard then falls back to a conservative component scan).
    """
    here = Path(__file__).resolve()
    for ancestor in here.parents:
        candidate = ancestor / VENDOR_DIR_NAME
        if candidate.is_dir() and (ancestor / "isaac_marl").is_dir():
            return candidate.resolve()
    return None


# Computed once at import (a handful of stat calls). May be None outside the repo.
_VENDOR_ROOT: Optional[Path] = _repo_vendor_root()


def _norm_component(part: str) -> str:
    """Normalize one path component the way the Windows filesystem does before comparison.

    Windows silently strips trailing dots and spaces from a component and is case-insensitive,
    so ``environment.``, ``ENVIRONMENT `` and ``environment`` all name the same directory.
    """
    return part.rstrip(" .").lower()


def _within_vendor(resolved: Path) -> bool:
    """Return True if ``resolved`` is at/under the vendor tree (Windows-normalized comparison)."""
    if _VENDOR_ROOT is None:
        # No known vendor root: be conservative — reject any component that names it.
        return any(_norm_component(part) == VENDOR_DIR_NAME for part in resolved.parts)
    vendor_parts = _VENDOR_ROOT.parts
    target_parts = resolved.parts
    if len(target_parts) < len(vendor_parts):
        return False
    for index, vpart in enumerate(vendor_parts):
        tpart = target_parts[index]
        if index == 0:  # anchor / drive, e.g. 'C:\\' — case-insensitive, never has trailing dot
            if tpart.lower() != vpart.lower():
                return False
        elif _norm_component(tpart) != _norm_component(vpart):
            return False
    return True


def _assert_not_under_vendor(path: Path) -> Path:
    """Resolve ``path`` and raise :class:`TelemetryPathError` if it lies under ``environment/**``.

    Compares against the repository's real vendor root with Windows component normalization, so a
    trailing-dot/space alias (``environment.``) cannot slip past and an unrelated ``environment``
    directory elsewhere on disk is not falsely rejected.
    """
    resolved = Path(path).resolve()
    if _within_vendor(resolved):
        raise TelemetryPathError(
            f"telemetry output path {resolved} resolves under the read-only vendor tree "
            f"'{VENDOR_DIR_NAME}/**' (contract C4 forbids writing there)"
        )
    return resolved


def _validate_segment(name: str, seg: object) -> str:
    """Validate that ``seg`` is a safe single path segment; return it, or raise ``ValueError``.

    Rejects: non-str/empty; separators (``/`` ``\\``) or a drive/colon (``:``); ``..``; a
    leading/trailing space or trailing dot (Windows would rewrite the on-disk name); anything
    outside ``[A-Za-z0-9_][A-Za-z0-9._-]*``; and any value that (normalized) names the vendor
    directory. This closes the drive-relative escape (``D:evil``) and vendor-name injection.
    """
    if not isinstance(seg, str) or not seg:
        raise ValueError(f"{name} must be a non-empty str, got {seg!r}")
    if any(sep in seg for sep in ("/", "\\", ":")) or ".." in seg:
        raise ValueError(f"{name} must be a simple path segment (no separators/drive/'..'), got {seg!r}")
    if seg != seg.strip() or seg.endswith("."):
        raise ValueError(f"{name} must not have leading/trailing spaces or a trailing dot, got {seg!r}")
    if not _SAFE_SEGMENT_RE.match(seg):
        raise ValueError(f"{name} must match [A-Za-z0-9_][A-Za-z0-9._-]*, got {seg!r}")
    if _norm_component(seg) == VENDOR_DIR_NAME:
        raise ValueError(f"{name} must not name the vendor tree '{VENDOR_DIR_NAME}', got {seg!r}")
    return seg


# --------------------------------------------------------------------------- #
# Hash / git / run-id helpers                                                   #
# --------------------------------------------------------------------------- #
def sha256_of_bytes(data: bytes) -> str:
    """Return the hex SHA-256 of ``data``."""
    return hashlib.sha256(data).hexdigest()


def sha256_of_file(path: str | os.PathLike[str]) -> str:
    """Return the hex SHA-256 of a file's contents (read in binary chunks)."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def current_git_sha(cwd: str | os.PathLike[str] | None = None) -> Optional[str]:
    """Return the current ``HEAD`` commit sha, or ``None`` if this is not a git repo.

    Never raises: a missing ``git`` executable, a non-repo directory, or any subprocess error
    all resolve to ``None`` (C4 allows a null ``git_sha``).
    """
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=os.fspath(cwd) if cwd is not None else None,
            capture_output=True,
            text=True,
            check=False,
        )
    except (OSError, ValueError):
        return None
    if completed.returncode != 0:
        return None
    sha = completed.stdout.strip()
    return sha or None


def make_run_id(tag: str, timestamp: str) -> str:
    """Compose a ``<RUN_ID>`` as ``<timestamp>_<tag>`` (C4: 'timestamp + short tag').

    ``timestamp`` is supplied by the caller (e.g. ``20260721-193237``) so the id is
    deterministic and this helper never reads the clock. Both parts are sanitized to a
    filesystem-safe ``[A-Za-z0-9._-]`` set.
    """
    safe_tag = "".join(ch if (ch.isalnum() or ch in "._-") else "-" for ch in tag).strip("-. ") or "run"
    safe_ts = "".join(ch if (ch.isalnum() or ch in "._-") else "-" for ch in timestamp).strip("-. ") or "0"
    return f"{safe_ts}_{safe_tag}"


def make_manifest(
    *,
    run_id: str,
    experiment_id: str,
    role: str,
    config_path: str,
    seed_roles: Mapping[str, int],
    device: str,
    split_id: str,
    git_sha: Optional[str] = None,
    config_sha256: Optional[str] = None,
    world_sdf_sha256: Optional[str] = None,
    contract_versions: Optional[Mapping[str, str]] = None,
    cwd: str | os.PathLike[str] | None = None,
    extra: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """Assemble a C4-valid ``run_manifest.json`` dict, filling defaults where sensible.

    - ``git_sha`` defaults to :func:`current_git_sha` (``None`` when not a git repo).
    - ``config_sha256`` defaults to the SHA-256 of ``config_path`` if that file exists,
      else the empty string (never guesses).
    - ``contract_versions`` defaults to ``active3d.contracts.CONTRACT_VERSIONS`` (imported
      lazily so plain ``import ...telemetry`` stays torch-free).
    - ``extra`` merges caller-supplied keys (C4 allows additional keys).

    The result is validated with :func:`~.schema.validate_manifest` before return.
    """
    if git_sha is None:
        git_sha = current_git_sha(cwd)
    if config_sha256 is None:
        config_sha256 = sha256_of_file(config_path) if config_path and os.path.isfile(config_path) else ""
    if contract_versions is None:
        from .. import contracts as _contracts  # lazy: avoid importing torch at module load

        contract_versions = dict(_contracts.CONTRACT_VERSIONS)

    manifest: dict[str, Any] = {
        "run_id": run_id,
        "experiment_id": experiment_id,
        "role": role,
        "git_sha": git_sha,
        "config_path": config_path,
        "config_sha256": config_sha256,
        "seed_roles": dict(seed_roles),
        "device": device,
        "world_sdf_sha256": world_sdf_sha256,
        "split_id": split_id,
        "contract_versions": dict(contract_versions),
    }
    if extra:
        for key, value in extra.items():
            if key not in manifest:
                manifest[key] = value
    validate_manifest(manifest)
    return manifest


# --------------------------------------------------------------------------- #
# RunWriter                                                                      #
# --------------------------------------------------------------------------- #
class RunWriter:
    """Writer for one C4 run directory. Use as a context manager or call :meth:`close`.

    Parameters
    ----------
    exp:
        Experiment id (the ``<exp>`` path segment, e.g. ``central3d_smoke``).
    run_id:
        Unique run id (the ``<RUN_ID>`` path segment; see :func:`make_run_id`).
    base_dir:
        Root under which ``runs/active_exploration_3d/<exp>/<run_id>/`` is created. Defaults
        to the current directory; tests pass a temp dir. If the resolved run directory lies
        under ``environment/**`` the constructor raises :class:`TelemetryPathError` **before**
        creating anything.
    create:
        When ``True`` (default) the run directory is created immediately (after the vendor
        guard passes).
    """

    def __init__(
        self,
        exp: str,
        run_id: str,
        base_dir: str | os.PathLike[str] = ".",
        *,
        create: bool = True,
    ) -> None:
        _validate_segment("exp", exp)
        _validate_segment("run_id", run_id)

        self.exp = exp
        self.run_id = run_id
        self._base_dir = Path(base_dir)
        run_dir = self._base_dir.joinpath(*RUNS_SUBDIR, exp, run_id)
        # Guard BEFORE any filesystem mutation.
        self.run_dir = _assert_not_under_vendor(run_dir)

        self._metrics_handle = None
        self._episodes_handle = None
        self._closed = False

        if create:
            self.run_dir.mkdir(parents=True, exist_ok=True)

    # -- paths --------------------------------------------------------------- #
    @property
    def manifest_path(self) -> Path:
        return self.run_dir / "run_manifest.json"

    @property
    def metrics_path(self) -> Path:
        return self.run_dir / "metrics.jsonl"

    @property
    def episodes_path(self) -> Path:
        return self.run_dir / "episodes.jsonl"

    @property
    def frames_dir(self) -> Path:
        path = self.run_dir / "frames"
        _assert_not_under_vendor(path)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def checkpoints_dir(self) -> Path:
        path = self.run_dir / "checkpoints"
        _assert_not_under_vendor(path)
        path.mkdir(parents=True, exist_ok=True)
        return path

    # -- manifest ------------------------------------------------------------ #
    def write_manifest(self, manifest: Mapping[str, Any]) -> Path:
        """Validate and write ``run_manifest.json`` (write-once).

        Raises :class:`FileExistsError` if a manifest already exists — C4 forbids overwriting
        run artifacts. Returns the manifest path.
        """
        self._check_open()
        validate_manifest(manifest)
        path = _assert_not_under_vendor(self.manifest_path)
        if path.exists():
            raise FileExistsError(f"run_manifest.json already exists at {path}; refusing to overwrite (C4)")
        self.run_dir.mkdir(parents=True, exist_ok=True)
        # Write to a temp sibling then atomically replace, so a crash never leaves a partial file.
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(dict(manifest), handle, ensure_ascii=True, indent=2, sort_keys=False)
            handle.write("\n")
        os.replace(tmp, path)
        return path

    # -- jsonl appends ------------------------------------------------------- #
    def append_metric(self, record: Mapping[str, Any]) -> None:
        """Validate and append one line to ``metrics.jsonl`` (append-only)."""
        self._check_open()
        validate_metric_record(record)
        if self._metrics_handle is None:
            _assert_not_under_vendor(self.metrics_path)
            self.run_dir.mkdir(parents=True, exist_ok=True)
            self._metrics_handle = open(self.metrics_path, "a", encoding="utf-8", newline="\n")
        self._write_line(self._metrics_handle, record)

    def append_episode(self, record: Mapping[str, Any]) -> None:
        """Validate and append one line to ``episodes.jsonl`` (append-only)."""
        self._check_open()
        validate_episode_record(record)
        if self._episodes_handle is None:
            _assert_not_under_vendor(self.episodes_path)
            self.run_dir.mkdir(parents=True, exist_ok=True)
            self._episodes_handle = open(self.episodes_path, "a", encoding="utf-8", newline="\n")
        self._write_line(self._episodes_handle, record)

    def log_decision(self, t: int, **fields: Any) -> None:
        """Convenience: append a ``kind='decision'`` metric record at counter ``t``."""
        self.append_metric({"t": int(t), "kind": "decision", **fields})

    def log_update(self, t: int, **fields: Any) -> None:
        """Convenience: append a ``kind='update'`` metric record at counter ``t``."""
        self.append_metric({"t": int(t), "kind": "update", **fields})

    # -- lifecycle ----------------------------------------------------------- #
    def flush(self) -> None:
        for handle in (self._metrics_handle, self._episodes_handle):
            if handle is not None:
                handle.flush()
                os.fsync(handle.fileno())

    def close(self) -> None:
        for name in ("_metrics_handle", "_episodes_handle"):
            handle = getattr(self, name)
            if handle is not None:
                handle.flush()
                handle.close()
                setattr(self, name, None)
        self._closed = True

    def __enter__(self) -> "RunWriter":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- internals ----------------------------------------------------------- #
    @staticmethod
    def _write_line(handle, record: Mapping[str, Any]) -> None:
        handle.write(json.dumps(dict(record), ensure_ascii=True, separators=(",", ":")))
        handle.write("\n")
        handle.flush()

    def _check_open(self) -> None:
        if self._closed:
            raise RuntimeError("RunWriter is closed; create a new writer for further output")
