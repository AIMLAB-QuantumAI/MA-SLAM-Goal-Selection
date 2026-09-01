"""OWNER: SCRIBE — run telemetry writer, contract C4 (SYNC-0).

Implements the ``run_manifest.json`` / ``metrics.jsonl`` / ``episodes.jsonl`` writers under
``runs/active_exploration_3d/<exp>/<RUN_ID>/`` per ``docs/agents/contracts/C4_telemetry.md``.
A writer **fails before writing** if any resolved output path lies under ``environment/**``.

Public surface:

- :class:`RunWriter` — the run-directory writer (context manager).
- :func:`make_manifest`, :func:`make_run_id`, :func:`sha256_of_file`, :func:`sha256_of_bytes`,
  :func:`current_git_sha` — manifest/hash/id helpers.
- :func:`validate_manifest`, :func:`validate_metric_record`, :func:`validate_episode_record`
  and the key constants — the C4 schema, so any role can validate telemetry it appends by hand
  (AGENT_PREAMBLE Section 13) without depending on :class:`RunWriter`.

The submodules are stdlib-only at import time (no torch, no Isaac).
"""

from __future__ import annotations

from .schema import (
    METRIC_KINDS,
    REQUIRED_EPISODE_KEYS,
    REQUIRED_MANIFEST_KEYS,
    TelemetrySchemaError,
    validate_episode_record,
    validate_manifest,
    validate_metric_record,
)
from .writer import (
    RUNS_SUBDIR,
    VENDOR_DIR_NAME,
    RunWriter,
    TelemetryPathError,
    current_git_sha,
    make_manifest,
    make_run_id,
    sha256_of_bytes,
    sha256_of_file,
)

__all__ = [
    # writer
    "RunWriter",
    "TelemetryPathError",
    "RUNS_SUBDIR",
    "VENDOR_DIR_NAME",
    "make_manifest",
    "make_run_id",
    "sha256_of_file",
    "sha256_of_bytes",
    "current_git_sha",
    # schema
    "TelemetrySchemaError",
    "REQUIRED_MANIFEST_KEYS",
    "REQUIRED_EPISODE_KEYS",
    "METRIC_KINDS",
    "validate_manifest",
    "validate_metric_record",
    "validate_episode_record",
]
