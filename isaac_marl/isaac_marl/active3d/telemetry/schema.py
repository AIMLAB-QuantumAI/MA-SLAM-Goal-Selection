"""OWNER: SCRIBE — contract-C4 telemetry record schemas + validators.

This module is the *authoritative in-code* statement of the C4 JSONL/manifest schema
(``docs/agents/contracts/C4_telemetry.md``). It is deliberately dependency-light — **stdlib
only, no torch, no Isaac** — so any role can import it to validate the telemetry it appends
(AGENT_PREAMBLE Section 13), whether or not it uses SCRIBE's :class:`~.writer.RunWriter`.

The prose contract in ``C4_telemetry.md`` is the source of truth; if this code and that doc
disagree, that is a bug — file a CCR, do not silently diverge.

Three record kinds:

- ``run_manifest.json``  -> :func:`validate_manifest`
- ``metrics.jsonl`` line -> :func:`validate_metric_record`
- ``episodes.jsonl`` line -> :func:`validate_episode_record`

Each validator raises :class:`TelemetrySchemaError` (a ``ValueError``) with an explicit message
on the first violation, and returns ``None`` on success. Extra keys are always allowed (C4:
"Extra keys are allowed"). The validators enforce the required keys and their types, plus
non-negativity of the inherently-non-negative episode **count** fields (``decisions``,
``collision_events``, ``idle_selections``, ``duplicate_selections``, ``episode``); they do **not**
add value bounds that C4 does not state (e.g. the metric counter ``t`` may be any int).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

__all__ = [
    "TelemetrySchemaError",
    "REQUIRED_MANIFEST_KEYS",
    "REQUIRED_EPISODE_KEYS",
    "METRIC_KINDS",
    "validate_manifest",
    "validate_metric_record",
    "validate_episode_record",
]


class TelemetrySchemaError(ValueError):
    """Raised when a telemetry record violates the frozen C4 schema."""


# --------------------------------------------------------------------------- #
# C4 required keys (frozen — see docs/agents/contracts/C4_telemetry.md)         #
# --------------------------------------------------------------------------- #
REQUIRED_MANIFEST_KEYS: tuple[str, ...] = (
    "run_id",
    "experiment_id",
    "role",
    "git_sha",           # str, or null when the tree is not a git repo
    "config_path",
    "config_sha256",
    "seed_roles",        # mapping name -> seed
    "device",
    "world_sdf_sha256",  # str, or null when unavailable
    "split_id",
    "contract_versions", # mapping "C1".."C7" -> version string
)

REQUIRED_EPISODE_KEYS: tuple[str, ...] = (
    "episode",
    "scenario_id",
    "decisions",
    "final_coverage",
    "team_return",
    "distance",
    "collision_events",
    "idle_selections",
    "duplicate_selections",
    "end_reason",
)

METRIC_KINDS: tuple[str, ...] = ("decision", "update")


# --------------------------------------------------------------------------- #
# Small type helpers (note: in JSON, ``bool`` is a subclass of ``int`` in      #
# Python, so integer checks must exclude bool explicitly).                      #
# --------------------------------------------------------------------------- #
def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TelemetrySchemaError(message)


def _require_mapping(name: str, value: Any) -> Mapping:
    if not isinstance(value, Mapping):
        raise TelemetrySchemaError(f"{name} must be a mapping/dict, got {type(value).__name__}")
    return value


# --------------------------------------------------------------------------- #
# run_manifest.json                                                             #
# --------------------------------------------------------------------------- #
def validate_manifest(manifest: Any) -> None:
    """Validate a ``run_manifest.json`` object against C4.

    Enforces presence of every :data:`REQUIRED_MANIFEST_KEYS` key and the type of each
    value (``git_sha`` and ``world_sdf_sha256`` may be ``None``; ``seed_roles`` and
    ``contract_versions`` must be mappings). Extra keys are permitted.
    """
    obj = _require_mapping("manifest", manifest)

    missing = [key for key in REQUIRED_MANIFEST_KEYS if key not in obj]
    _require(not missing, f"manifest missing required keys: {missing}")

    # C4 lists these as required keys and constrains their type; it does not require non-emptiness,
    # so the schema enforces type only. (RunWriter separately rejects an empty/unsafe run_id/exp
    # when it uses them as filesystem path segments — see writer._validate_segment.)
    _require(isinstance(obj["run_id"], str), "manifest['run_id'] must be a str")
    _require(isinstance(obj["experiment_id"], str), "manifest['experiment_id'] must be a str")
    _require(isinstance(obj["role"], str), "manifest['role'] must be a str")
    _require(
        obj["git_sha"] is None or isinstance(obj["git_sha"], str),
        "manifest['git_sha'] must be a str or null",
    )
    _require(isinstance(obj["config_path"], str), "manifest['config_path'] must be a str")
    _require(isinstance(obj["config_sha256"], str), "manifest['config_sha256'] must be a str")

    seed_roles = _require_mapping("manifest['seed_roles']", obj["seed_roles"])
    for key, val in seed_roles.items():
        _require(isinstance(key, str), f"manifest['seed_roles'] key {key!r} must be a str")
        _require(
            _is_int(val),
            f"manifest['seed_roles'][{key!r}] must be an int seed, got {type(val).__name__}",
        )

    _require(isinstance(obj["device"], str), "manifest['device'] must be a str")
    _require(
        obj["world_sdf_sha256"] is None or isinstance(obj["world_sdf_sha256"], str),
        "manifest['world_sdf_sha256'] must be a str or null",
    )
    _require(isinstance(obj["split_id"], str), "manifest['split_id'] must be a str")

    versions = _require_mapping("manifest['contract_versions']", obj["contract_versions"])
    for key, val in versions.items():
        _require(isinstance(key, str), f"manifest['contract_versions'] key {key!r} must be a str")
        _require(
            isinstance(val, str),
            f"manifest['contract_versions'][{key!r}] must be a str version, got {type(val).__name__}",
        )


# --------------------------------------------------------------------------- #
# metrics.jsonl line                                                            #
# --------------------------------------------------------------------------- #
def validate_metric_record(record: Any) -> None:
    """Validate one ``metrics.jsonl`` line against C4.

    Requires ``t`` (a non-negative int monotonic counter) and ``kind`` (one of
    :data:`METRIC_KINDS`). All other keys are free-form and allowed.
    """
    obj = _require_mapping("metric record", record)
    _require("t" in obj, "metric record missing required key 't'")
    _require("kind" in obj, "metric record missing required key 'kind'")
    # C4 types 't' as an int monotonic counter; it does not bound its sign, so only the type is
    # enforced here (a lone record cannot violate monotonicity).
    _require(_is_int(obj["t"]), f"metric record 't' must be an int, got {type(obj['t']).__name__}")
    _require(
        obj["kind"] in METRIC_KINDS,
        f"metric record 'kind' must be one of {METRIC_KINDS}, got {obj['kind']!r}",
    )


# --------------------------------------------------------------------------- #
# episodes.jsonl line                                                           #
# --------------------------------------------------------------------------- #
def validate_episode_record(record: Any) -> None:
    """Validate one ``episodes.jsonl`` line against C4.

    Requires all :data:`REQUIRED_EPISODE_KEYS`. Counts (``episode``, ``decisions``,
    ``collision_events``, ``idle_selections``, ``duplicate_selections``) must be ints;
    ``final_coverage``/``team_return``/``distance`` must be numbers; ``scenario_id`` and
    ``end_reason`` must be strings. Extra keys are permitted.
    """
    obj = _require_mapping("episode record", record)

    missing = [key for key in REQUIRED_EPISODE_KEYS if key not in obj]
    _require(not missing, f"episode record missing required keys: {missing}")

    for key in ("episode", "decisions", "collision_events", "idle_selections", "duplicate_selections"):
        _require(_is_int(obj[key]), f"episode record[{key!r}] must be an int, got {type(obj[key]).__name__}")
        _require(obj[key] >= 0, f"episode record[{key!r}] must be >= 0")

    for key in ("final_coverage", "team_return", "distance"):
        _require(
            _is_number(obj[key]),
            f"episode record[{key!r}] must be a number, got {type(obj[key]).__name__}",
        )

    _require(isinstance(obj["scenario_id"], str), "episode record['scenario_id'] must be a str")
    _require(isinstance(obj["end_reason"], str), "episode record['end_reason'] must be a str")
