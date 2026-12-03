#!/usr/bin/env python3
"""Single-writer persistent queue for the active-exploration 3D research program."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any, Iterable


SCHEMA_VERSION = "active-exploration-autonomy-v1"
ITEM_STATUSES = {
    "PLANNED", "READY", "RUNNING", "PASS", "PARTIAL", "BLOCKED", "FAILED",
    "SUPERSEDED", "COMPLETE",
}
COMPLETE_STATUSES = {"PASS", "PARTIAL", "BLOCKED", "FAILED", "SUPERSEDED", "COMPLETE"}
CLI_COMPLETE_STATUSES = {"PASS", "PARTIAL", "BLOCKED", "FAILED"}
REQUIRED_ITEM_FIELDS = (
    "id", "task_id", "title", "active_role", "priority", "status", "depends_on",
    "attempt", "max_attempts", "single_change", "preconditions", "acceptance_criteria",
    "authorized_paths", "commands", "expected_artifacts", "on_pass", "on_partial",
    "on_failure", "result_log", "result_summary",
)
REQUIRED_STATE_FIELDS = (
    "queue_id", "active_item_id", "active_role", "last_completed_item_id",
    "last_event_sha256", "heartbeat_utc", "process_id", "host", "terminal_status",
    "hard_blocker",
)


class QueueError(RuntimeError):
    """Raised when the durable queue cannot be used without violating its contract."""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def default_repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def paths_for(root: Path) -> dict[str, Path]:
    base = root.resolve() / "docs" / "agents" / "autonomy"
    return {
        "root": root.resolve(),
        "base": base,
        "queue": base / "queue.json",
        "state": base / "state.json",
        "events": base / "events.jsonl",
        "locks": base / "locks",
        "lock": base / "locks" / "queue.lock",
    }


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def pretty_bytes(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json_write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = pretty_bytes(value)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise QueueError(f"cannot read valid JSON from {path}: {exc}") from exc


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_item(item: Any) -> None:
    if not isinstance(item, dict):
        raise QueueError("queue item must be a JSON object")
    missing = [key for key in REQUIRED_ITEM_FIELDS if key not in item]
    if missing:
        raise QueueError(f"queue item missing fields: {missing}")
    for key in ("id", "task_id", "title", "active_role", "single_change"):
        if not isinstance(item[key], str) or not item[key].strip():
            raise QueueError(f"item {key} must be a non-empty string")
    if item["status"] not in ITEM_STATUSES:
        raise QueueError(f"invalid item status {item['status']!r}")
    if not _is_int(item["priority"]):
        raise QueueError("item priority must be an integer")
    if not _is_int(item["attempt"]) or item["attempt"] < 0:
        raise QueueError("item attempt must be a non-negative integer")
    if not _is_int(item["max_attempts"]) or item["max_attempts"] < 1:
        raise QueueError("item max_attempts must be a positive integer")
    if item["attempt"] > item["max_attempts"]:
        raise QueueError("item attempt exceeds max_attempts")
    for key in ("depends_on", "preconditions", "acceptance_criteria", "authorized_paths", "commands", "expected_artifacts"):
        if not isinstance(item[key], list) or not all(isinstance(x, str) for x in item[key]):
            raise QueueError(f"item {key} must be an array of strings")
    if len(set(item["depends_on"])) != len(item["depends_on"]):
        raise QueueError("item dependencies must be unique")
    for raw in item["authorized_paths"]:
        normalized = raw.replace("\\", "/").strip("./")
        if normalized == "environment" or normalized.startswith("environment/"):
            raise QueueError(f"vendor path is never authorized: {raw}")
    if item["result_log"] is not None and not isinstance(item["result_log"], str):
        raise QueueError("item result_log must be null or a string")
    if item["result_summary"] is not None and not isinstance(item["result_summary"], (str, dict)):
        raise QueueError("item result_summary must be null, string, or object")
    for key in ("on_pass", "on_partial", "on_failure"):
        if not isinstance(item[key], (str, list, dict)):
            raise QueueError(f"item {key} must be a string, array, or object")


def validate_queue(queue: Any) -> None:
    if not isinstance(queue, dict) or queue.get("schema_version") != SCHEMA_VERSION:
        raise QueueError("queue schema_version is missing or unsupported")
    for key in ("queue_id", "created_utc", "updated_utc", "items"):
        if key not in queue:
            raise QueueError(f"queue missing field {key}")
    if not isinstance(queue["queue_id"], str) or not queue["queue_id"]:
        raise QueueError("queue_id must be a non-empty string")
    if not isinstance(queue["items"], list) or not queue["items"]:
        raise QueueError("queue items must be a non-empty array")
    ids: list[str] = []
    for item in queue["items"]:
        validate_item(item)
        ids.append(item["id"])
    if len(ids) != len(set(ids)):
        raise QueueError("queue item IDs must be unique")
    known = set(ids)
    for item in queue["items"]:
        unknown = sorted(set(item["depends_on"]) - known)
        if unknown:
            raise QueueError(f"item {item['id']} has unknown dependencies: {unknown}")
        if item["id"] in item["depends_on"]:
            raise QueueError(f"item {item['id']} depends on itself")
    _detect_dependency_cycle(queue["items"])


def _detect_dependency_cycle(items: list[dict[str, Any]]) -> None:
    deps = {item["id"]: set(item["depends_on"]) for item in items}
    visiting: set[str] = set()
    visited: set[str] = set()
    def visit(item_id: str) -> None:
        if item_id in visiting:
            raise QueueError(f"dependency cycle includes {item_id}")
        if item_id in visited:
            return
        visiting.add(item_id)
        for dep in deps[item_id]:
            visit(dep)
        visiting.remove(item_id)
        visited.add(item_id)
    for item_id in deps:
        visit(item_id)


def validate_state(state: Any) -> None:
    if not isinstance(state, dict) or state.get("schema_version") != SCHEMA_VERSION:
        raise QueueError("state schema_version is missing or unsupported")
    missing = [key for key in REQUIRED_STATE_FIELDS if key not in state]
    if missing:
        raise QueueError(f"state missing fields: {missing}")
    for key in ("queue_sha256", "events_sha256", "event_count"):
        if key not in state:
            raise QueueError(f"state missing integrity field {key}")


def read_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    previous = "0" * 64
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                if not line.endswith("\n"):
                    raise QueueError(f"events line {line_number} lacks a terminating newline")
                event = json.loads(line, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
                if event.get("seq") != line_number:
                    raise QueueError(f"events line {line_number} has non-monotonic seq")
                if event.get("schema_version") != SCHEMA_VERSION:
                    raise QueueError(f"events line {line_number} has unsupported schema")
                if event.get("previous_event_sha256") != previous:
                    raise QueueError(f"events line {line_number} breaks previous hash chain")
                actual = event.get("event_sha256")
                body = dict(event)
                body.pop("event_sha256", None)
                expected = sha256_bytes(canonical_bytes(body))
                if actual != expected:
                    raise QueueError(f"events line {line_number} has invalid event hash")
                previous = actual
                events.append(event)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        if isinstance(exc, QueueError):
            raise
        raise QueueError(f"cannot read events from {path}: {exc}") from exc
    if not events:
        raise QueueError("events ledger is empty")
    return events


def append_event(path: Path, event_name: str, item_id: str | None, payload: dict[str, Any], previous: str, seq: int) -> dict[str, Any]:
    event = {
        "schema_version": SCHEMA_VERSION,
        "seq": seq,
        "timestamp_utc": utc_now(),
        "event": event_name,
        "item_id": item_id,
        "payload": payload,
        "previous_event_sha256": previous,
    }
    event["event_sha256"] = sha256_bytes(canonical_bytes(event))
    line = canonical_bytes(event) + b"\n"
    with path.open("ab") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())
    return event


def replay_events(events: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    first = events[0]
    if first["event"] != "QUEUE_INITIALIZED":
        raise QueueError("first event must be QUEUE_INITIALIZED")
    queue = copy.deepcopy(first["payload"]["queue"])
    state = {
        "queue_id": queue["queue_id"], "active_item_id": None, "active_role": None,
        "last_completed_item_id": None, "terminal_status": "ACTIVE", "hard_blocker": None,
    }
    for event in events[1:]:
        item_id = event["item_id"]
        payload = event["payload"]
        by_id = {item["id"]: item for item in queue["items"]}
        if event["event"] == "ITEM_ENQUEUED":
            item = copy.deepcopy(payload["item"])
            if item["id"] in by_id:
                raise QueueError(f"event replay duplicates item {item['id']}")
            queue["items"].append(item)
        elif event["event"] == "ITEM_CLAIMED":
            if item_id not in by_id:
                raise QueueError(f"event replay references unknown item {item_id}")
            by_id[item_id]["status"] = "RUNNING"
            by_id[item_id]["attempt"] = payload["attempt"]
            state["active_item_id"] = item_id
            state["active_role"] = by_id[item_id]["active_role"]
        elif event["event"] == "ITEM_COMPLETED":
            if item_id not in by_id:
                raise QueueError(f"event replay references unknown item {item_id}")
            by_id[item_id]["status"] = payload["status"]
            by_id[item_id]["result_log"] = payload["result_log"]
            by_id[item_id]["result_summary"] = payload["result_summary"]
            for ready_id in payload.get("ready_item_ids", []):
                if ready_id not in by_id:
                    raise QueueError(f"event replay readies unknown item {ready_id}")
                by_id[ready_id]["status"] = "READY"
            state["active_item_id"] = None
            state["active_role"] = None
            state["last_completed_item_id"] = item_id
            if payload.get("hard_blocker"):
                state["terminal_status"] = "BLOCKED"
                state["hard_blocker"] = payload["hard_blocker"]
            if item_id == "AUTO-999" and payload["status"] == "PASS":
                state["terminal_status"] = "COMPLETE"
        elif event["event"] == "QUEUE_RESUMED":
            authority = payload.get("authority")
            reason = payload.get("reason")
            previous_hard_blocker = payload.get("previous_hard_blocker")
            if state["terminal_status"] != "BLOCKED" or state["active_item_id"] is not None:
                raise QueueError("QUEUE_RESUMED must follow an inactive BLOCKED state")
            if not isinstance(authority, str) or not authority.strip():
                raise QueueError("QUEUE_RESUMED authority must be a non-empty string")
            if not isinstance(reason, str) or not reason.strip():
                raise QueueError("QUEUE_RESUMED reason must be a non-empty string")
            if previous_hard_blocker != state["hard_blocker"]:
                raise QueueError("QUEUE_RESUMED previous_hard_blocker does not match replay state")
            state["terminal_status"] = "ACTIVE"
            state["hard_blocker"] = None
        elif event["event"] == "LOCK_RECOVERED":
            pass
        else:
            raise QueueError(f"unsupported event type during replay: {event['event']}")
        queue["updated_utc"] = event["timestamp_utc"]
    validate_queue(queue)
    return queue, state


def _find_item(queue: dict[str, Any], item_id: str) -> dict[str, Any]:
    for item in queue["items"]:
        if item["id"] == item_id:
            return item
    raise QueueError(f"unknown queue item {item_id}")


def _dependencies_pass(queue: dict[str, Any], item: dict[str, Any]) -> bool:
    statuses = {candidate["id"]: candidate["status"] for candidate in queue["items"]}
    return all(statuses.get(dep) == "PASS" for dep in item["depends_on"])


def _refresh_ready(queue: dict[str, Any]) -> list[str]:
    ready: list[str] = []
    for item in queue["items"]:
        if item["status"] == "PLANNED" and _dependencies_pass(queue, item):
            item["status"] = "READY"
            ready.append(item["id"])
    return ready


def _validate_result_log(root: Path, log_value: str) -> str:
    path = Path(log_value)
    if path.is_absolute():
        resolved = path.resolve()
    else:
        resolved = (root / path).resolve()
    try:
        relative = resolved.relative_to(root.resolve()).as_posix()
    except ValueError as exc:
        raise QueueError("result log must resolve inside the repository") from exc
    if not resolved.is_file():
        raise QueueError(f"result log does not exist: {relative}")
    return relative


def verify_disk(paths: dict[str, Path]) -> dict[str, Any]:
    required = (paths["queue"], paths["state"], paths["events"])
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise QueueError(f"queue ledger files missing: {missing}")
    queue = read_json(paths["queue"])
    state = read_json(paths["state"])
    validate_queue(queue)
    validate_state(state)
    events = read_events(paths["events"])
    queue_hash = file_sha256(paths["queue"])
    events_hash = file_sha256(paths["events"])
    if state["queue_sha256"] != queue_hash:
        raise QueueError("state queue_sha256 does not match queue.json")
    if state["events_sha256"] != events_hash:
        raise QueueError("state events_sha256 does not match events.jsonl")
    if state["event_count"] != len(events):
        raise QueueError("state event_count does not match events ledger")
    if state["last_event_sha256"] != events[-1]["event_sha256"]:
        raise QueueError("state last_event_sha256 does not match event chain")
    if state["queue_id"] != queue["queue_id"]:
        raise QueueError("queue_id differs between queue and state")
    replayed_queue, replayed_state = replay_events(events)
    for key in ("schema_version", "queue_id", "created_utc", "updated_utc", "items"):
        if replayed_queue[key] != queue[key]:
            raise QueueError(f"queue projection differs from event replay at {key}")
    for key in ("active_item_id", "active_role", "last_completed_item_id", "terminal_status", "hard_blocker"):
        if replayed_state[key] != state[key]:
            raise QueueError(f"state projection differs from event replay at {key}")
    running = [item for item in queue["items"] if item["status"] == "RUNNING"]
    if len(running) > 1:
        raise QueueError("more than one queue item is RUNNING")
    if running and state["active_item_id"] != running[0]["id"]:
        raise QueueError("RUNNING item does not match active_item_id")
    if not running and state["active_item_id"] is not None:
        raise QueueError("active_item_id exists without a RUNNING item")
    for item in queue["items"]:
        if item["status"] == "READY" and not _dependencies_pass(queue, item):
            raise QueueError(f"READY item {item['id']} has unmet dependencies")
        if item["status"] in COMPLETE_STATUSES and item["result_log"]:
            _validate_result_log(paths["root"], item["result_log"])
    return {
        "queue_id": queue["queue_id"], "items": len(queue["items"]), "events": len(events),
        "active_item_id": state["active_item_id"], "terminal_status": state["terminal_status"],
        "queue_sha256": queue_hash, "events_sha256": events_hash,
        "last_event_sha256": events[-1]["event_sha256"],
    }


def pid_alive(pid: int) -> bool:
    if not _is_int(pid) or pid <= 0:
        return False
    if os.name == "nt":
        # On Windows os.kill(pid, 0) is not a harmless existence probe: CPython routes
        # non-CTRL signals through TerminateProcess. Query a process handle instead.
        import ctypes

        process_query_limited_information = 0x1000
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
        if handle:
            kernel32.CloseHandle(handle)
            return True
        # Access denied means a protected process exists; invalid parameter means absent.
        return ctypes.get_last_error() == 5
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


class QueueLock:
    def __init__(self, paths: dict[str, Path], command: str) -> None:
        self.paths = paths
        self.command = command
        self.acquired = False
        self.recovered: dict[str, Any] | None = None

    def __enter__(self) -> "QueueLock":
        self.paths["locks"].mkdir(parents=True, exist_ok=True)
        payload = {"pid": os.getpid(), "host": socket.gethostname(), "created_utc": utc_now(), "command": self.command}
        try:
            fd = os.open(self.paths["lock"], os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        except FileExistsError:
            stale = read_json(self.paths["lock"])
            if stale.get("host") != socket.gethostname():
                raise QueueError(f"queue locked by unverifiable host {stale.get('host')}")
            if pid_alive(stale.get("pid")):
                raise QueueError(f"queue locked by live PID {stale.get('pid')}")
            verify_disk(self.paths)
            self.paths["lock"].unlink()
            self.recovered = stale
            try:
                fd = os.open(self.paths["lock"], os.O_WRONLY | os.O_CREAT | os.O_EXCL)
            except FileExistsError as exc:
                raise QueueError("another writer acquired the queue during stale recovery") from exc
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=True, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.acquired = True
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        if self.acquired:
            try:
                self.paths["lock"].unlink()
            except FileNotFoundError:
                pass
            self.acquired = False


def default_seed_items(primary_log: str) -> list[dict[str, Any]]:
    common = {"attempt": 0, "result_log": None, "result_summary": None}
    auto = {
        **common,
        "id": "AUTO-000", "task_id": "AUTO-000", "title": "Queue and governance bootstrap",
        "active_role": "ORCHESTRATOR", "priority": 0, "status": "READY", "depends_on": [],
        "max_attempts": 1,
        "single_change": "Establish one persistent queue/governance layer and approved C7 v2 without runtime behavior changes.",
        "preconditions": ["Canonical TASK-017/018 PASS and TASK-019/019A/019A1 PARTIAL verified", "Vendor snapshot exact", "No existing autonomy queue"],
        "acceptance_criteria": ["Atomic single-writer queue and CLI lifecycle verify", "C7 v1 byte-identical and C7 v2 approved", "TASK-019A1 and figure/video policies recorded"],
        "authorized_paths": ["docs/agents/autonomy/**", "docs/agents/logs/ORCHESTRATOR/**", "isaac_marl/tools/autonomy/**", "docs/agents/contracts/C7_isaac_backend_v2.md", "docs/agents/AGENT_ROSTER.md (append-only addendum)", "docs/agents/CONTRACT_CHANGE_REQUESTS.md (append-only)", "docs/agents/STATUS_BOARD.md (append-only)", "docs/research/DECISIONS.md (append-only)", "docs/research/logs/TASK-AUTO-000_*", "docs/research/TASK_LOG_INDEX.md (append-only)"],
        "commands": ["python -B isaac_marl/tools/autonomy/queue_cli.py verify", "python -B isaac_marl/tools/autonomy/test_queue_cli.py"],
        "expected_artifacts": [primary_log, "docs/agents/autonomy/queue.json", "docs/agents/autonomy/state.json", "docs/agents/autonomy/events.jsonl"],
        "on_pass": {"ready": ["TERRA-019A2"]}, "on_partial": {"hard_stop": "bootstrap integrity incomplete"}, "on_failure": {"hard_stop": "bootstrap integrity failed"},
    }
    terra = {
        **common,
        "id": "TERRA-019A2", "task_id": "TERRA-019A2", "title": "Diagnose wheel-ground/base coupling",
        "active_role": "TERRA", "priority": 10, "status": "PLANNED", "depends_on": ["AUTO-000"],
        "max_attempts": 1,
        "single_change": "Measure and classify one physical-drive blocker without changing production drive behavior.",
        "preconditions": ["AUTO-000 PASS", "Fresh Isaac process", "TASK-019A1 artifacts immutable", "No production drive behavior edit"],
        "acceptance_criteria": ["All five bounded command phases recorded per control tick for LoCoBot and Stretch", "Four required diagnostic PNGs generated from persisted traces", "Exactly one allowed diagnosis issued", "Vendor and history remain exact"],
        "authorized_paths": ["isaac_marl/isaac_marl/active3d/isaac/**", "isaac_marl/tools/probe_*.py", "isaac_marl/tests/a3d/test_isaac_*.py", "docs/agents/logs/TERRA/**", "results/active_exploration/isaac3d_drive_diagnostic/**", "docs/research/logs/TASK-TERRA-019A2_*", "docs/research/TASK_LOG_INDEX.md (append-only)", "docs/agents/STATUS_BOARD.md (append-only)"],
        "commands": ["fresh Isaac diagnostic process: zero, low straight, medium straight, reverse, in-place turn", "pure trace plotter", "focused and protected tests"],
        "expected_artifacts": ["diagnostic trace and summary", "wheel_command_vs_measured.png", "expected_vs_measured_base_motion.png", "contact_force_and_slip.png", "joint_effort_and_velocity.png"],
        "on_pass": {"enqueue": "one TERRA-019A3-<DIAGNOSIS> repair only"}, "on_partial": {"enqueue": "one narrower measurement item, then hard stop if unresolved"}, "on_failure": {"hard_stop_if": "fresh physical diagnostic is invalid or unavailable after toolchain diagnosis"},
    }
    return [auto, terra]


def _base_state(queue_id: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION, "queue_id": queue_id, "active_item_id": None,
        "active_role": None, "last_completed_item_id": None, "last_event_sha256": "0" * 64,
        "heartbeat_utc": utc_now(), "process_id": os.getpid(), "host": socket.gethostname(),
        "terminal_status": "ACTIVE", "hard_blocker": None, "queue_sha256": "",
        "events_sha256": "", "event_count": 0,
    }


def _commit(paths: dict[str, Path], queue: dict[str, Any], state: dict[str, Any], event_name: str, item_id: str | None, payload: dict[str, Any]) -> dict[str, Any]:
    events = read_events(paths["events"])
    queue["updated_utc"] = utc_now()
    atomic_json_write(paths["queue"], queue)
    event = append_event(paths["events"], event_name, item_id, payload, events[-1]["event_sha256"], len(events) + 1)
    state.update({
        "last_event_sha256": event["event_sha256"], "heartbeat_utc": event["timestamp_utc"],
        "process_id": os.getpid(), "host": socket.gethostname(),
        "queue_sha256": file_sha256(paths["queue"]), "events_sha256": file_sha256(paths["events"]),
        "event_count": len(events) + 1,
    })
    atomic_json_write(paths["state"], state)
    return event


def command_init(paths: dict[str, Path], args: argparse.Namespace) -> dict[str, Any]:
    if any(paths[key].exists() for key in ("queue", "state", "events")):
        raise QueueError("queue already exists; use resume, never init a second queue")
    with QueueLock(paths, "init"):
        created = utc_now()
        queue = {"schema_version": SCHEMA_VERSION, "queue_id": args.queue_id, "created_utc": created, "updated_utc": created, "items": default_seed_items(args.primary_log)}
        validate_queue(queue)
        state = _base_state(args.queue_id)
        atomic_json_write(paths["queue"], queue)
        paths["events"].parent.mkdir(parents=True, exist_ok=True)
        with paths["events"].open("xb"):
            pass
        event = append_event(paths["events"], "QUEUE_INITIALIZED", None, {"queue": queue}, "0" * 64, 1)
        state.update({"last_event_sha256": event["event_sha256"], "heartbeat_utc": event["timestamp_utc"], "queue_sha256": file_sha256(paths["queue"]), "events_sha256": file_sha256(paths["events"]), "event_count": 1})
        atomic_json_write(paths["state"], state)
    return verify_disk(paths)


def command_status(paths: dict[str, Path]) -> dict[str, Any]:
    summary = verify_disk(paths)
    queue = read_json(paths["queue"]); state = read_json(paths["state"])
    summary["state"] = {key: state[key] for key in REQUIRED_STATE_FIELDS}
    summary["items_by_status"] = {status: sum(item["status"] == status for item in queue["items"]) for status in sorted(ITEM_STATUSES)}
    return summary


def command_next(paths: dict[str, Path]) -> dict[str, Any]:
    verify_disk(paths)
    queue = read_json(paths["queue"]); state = read_json(paths["state"])
    if state["terminal_status"] != "ACTIVE":
        return {"next": None, "terminal_status": state["terminal_status"], "hard_blocker": state["hard_blocker"]}
    if state["active_item_id"]:
        return {"next": state["active_item_id"], "status": "RUNNING", "active_role": state["active_role"]}
    ready = sorted((item for item in queue["items"] if item["status"] == "READY" and _dependencies_pass(queue, item)), key=lambda item: (item["priority"], item["id"]))
    return {"next": ready[0]["id"] if ready else None, "status": ready[0]["status"] if ready else None, "active_role": ready[0]["active_role"] if ready else None}


def command_claim(paths: dict[str, Path], item_id: str) -> dict[str, Any]:
    with QueueLock(paths, f"claim {item_id}") as lock:
        verify_disk(paths)
        queue = read_json(paths["queue"]); state = read_json(paths["state"])
        if state["terminal_status"] != "ACTIVE" or state["active_item_id"] is not None:
            raise QueueError("queue is terminal or another item is already active")
        item = _find_item(queue, item_id)
        if item["status"] != "READY" or not _dependencies_pass(queue, item):
            raise QueueError(f"item {item_id} is not dependency-ready")
        if item["attempt"] >= item["max_attempts"]:
            raise QueueError(f"item {item_id} exhausted max_attempts")
        item["status"] = "RUNNING"; item["attempt"] += 1
        state["active_item_id"] = item_id; state["active_role"] = item["active_role"]
        if lock.recovered:
            _commit(paths, queue, state, "LOCK_RECOVERED", None, {"stale_lock": lock.recovered})
        event = _commit(paths, queue, state, "ITEM_CLAIMED", item_id, {"attempt": item["attempt"], "active_role": item["active_role"]})
    return {"claimed": item_id, "attempt": item["attempt"], "event_sha256": event["event_sha256"]}


def _parse_summary(value: str | None) -> Any:
    if value is None:
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return value
    if isinstance(parsed, (dict, str)):
        return parsed
    raise QueueError("--summary JSON must be an object or string")


def command_complete(paths: dict[str, Path], args: argparse.Namespace) -> dict[str, Any]:
    if args.status not in CLI_COMPLETE_STATUSES:
        raise QueueError(f"complete status must be one of {sorted(CLI_COMPLETE_STATUSES)}")
    with QueueLock(paths, f"complete {args.item}") as lock:
        verify_disk(paths)
        queue = read_json(paths["queue"]); state = read_json(paths["state"])
        item = _find_item(queue, args.item)
        if item["status"] != "RUNNING" or state["active_item_id"] != args.item:
            raise QueueError(f"item {args.item} is not the active RUNNING item")
        log_value = _validate_result_log(paths["root"], args.log)
        summary = _parse_summary(args.summary)
        item["status"] = args.status; item["result_log"] = log_value; item["result_summary"] = summary
        state["active_item_id"] = None; state["active_role"] = None; state["last_completed_item_id"] = args.item
        hard_blocker = None
        if isinstance(summary, dict):
            hard_blocker = summary.get("hard_blocker")
        if hard_blocker:
            state["terminal_status"] = "BLOCKED"; state["hard_blocker"] = str(hard_blocker)
        if args.item == "AUTO-999" and args.status == "PASS":
            state["terminal_status"] = "COMPLETE"
        ready = _refresh_ready(queue) if args.status == "PASS" else []
        if lock.recovered:
            _commit(paths, queue, state, "LOCK_RECOVERED", None, {"stale_lock": lock.recovered})
        event = _commit(paths, queue, state, "ITEM_COMPLETED", args.item, {"status": args.status, "result_log": log_value, "result_summary": summary, "ready_item_ids": ready, "hard_blocker": hard_blocker})
    return {"completed": args.item, "status": args.status, "ready_item_ids": ready, "terminal_status": state["terminal_status"], "event_sha256": event["event_sha256"]}


def _load_enqueue_value(raw: str) -> list[dict[str, Any]]:
    path = Path(raw)
    if path.is_file():
        value = read_json(path)
    else:
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise QueueError("enqueue argument must be a JSON file or JSON object/array") from exc
    items = value if isinstance(value, list) else [value]
    for item in items:
        validate_item(item)
    return items


def command_enqueue(paths: dict[str, Path], raw: str) -> dict[str, Any]:
    new_items = _load_enqueue_value(raw)
    with QueueLock(paths, "enqueue") as lock:
        verify_disk(paths)
        queue = read_json(paths["queue"]); state = read_json(paths["state"])
        if state["terminal_status"] != "ACTIVE":
            raise QueueError("cannot enqueue into a terminal queue")
        existing = {item["id"] for item in queue["items"]}
        new_ids = [item["id"] for item in new_items]
        if len(new_ids) != len(set(new_ids)) or existing.intersection(new_ids):
            raise QueueError("enqueued item IDs must be new and unique")
        all_ids = existing | set(new_ids)
        for item in new_items:
            unknown = set(item["depends_on"]) - all_ids
            if unknown:
                raise QueueError(f"enqueued item {item['id']} has unknown dependencies: {sorted(unknown)}")
            if item["status"] not in {"PLANNED", "READY"}:
                raise QueueError("new items must start PLANNED or READY")
        for item in new_items:
            queue["items"].append(copy.deepcopy(item))
        validate_queue(queue)
        for item in new_items:
            if item["status"] == "READY" and not _dependencies_pass(queue, item):
                raise QueueError(f"enqueued READY item {item['id']} has unmet dependencies")
        if lock.recovered:
            _commit(paths, queue, state, "LOCK_RECOVERED", None, {"stale_lock": lock.recovered})
        hashes = []
        for item in new_items:
            event = _commit(paths, queue, state, "ITEM_ENQUEUED", item["id"], {"item": item})
            hashes.append(event["event_sha256"])
    return {"enqueued": new_ids, "event_sha256": hashes}


def command_resume(paths: dict[str, Path]) -> dict[str, Any]:
    with QueueLock(paths, "resume"):
        summary = verify_disk(paths)
        state = read_json(paths["state"])
        state["heartbeat_utc"] = utc_now(); state["process_id"] = os.getpid(); state["host"] = socket.gethostname()
        atomic_json_write(paths["state"], state)
    return {"resumed": True, **summary, **command_next(paths)}


def _required_resume_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise QueueError(f"authorize-resume {field} must be a non-empty string")
    return value.strip()


def command_authorize_resume(paths: dict[str, Path], args: argparse.Namespace) -> dict[str, Any]:
    authority = _required_resume_text(args.authority, "authority")
    reason = _required_resume_text(args.reason, "reason")
    with QueueLock(paths, "authorize-resume") as lock:
        verify_disk(paths)
        queue = read_json(paths["queue"]); state = read_json(paths["state"])
        if state["terminal_status"] != "BLOCKED":
            raise QueueError("authorize-resume requires terminal_status BLOCKED")
        if state["active_item_id"] is not None or any(
            item["status"] == "RUNNING" for item in queue["items"]
        ):
            raise QueueError("authorize-resume requires no active or RUNNING item")
        previous_hard_blocker = state["hard_blocker"]
        if not isinstance(previous_hard_blocker, str) or not previous_hard_blocker.strip():
            raise QueueError("authorize-resume requires a recorded hard blocker")
        state["terminal_status"] = "ACTIVE"
        state["hard_blocker"] = None
        if lock.recovered:
            _commit(paths, queue, state, "LOCK_RECOVERED", None, {"stale_lock": lock.recovered})
        event = _commit(
            paths,
            queue,
            state,
            "QUEUE_RESUMED",
            None,
            {
                "authority": authority,
                "reason": reason,
                "previous_hard_blocker": previous_hard_blocker,
            },
        )
    return {
        "authorized_resume": True,
        "previous_hard_blocker": previous_hard_blocker,
        "terminal_status": state["terminal_status"],
        "event_sha256": event["event_sha256"],
        **command_next(paths),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=default_repo_root(), help="repository root (testing/diagnostics)")
    sub = parser.add_subparsers(dest="command", required=True)
    p_init = sub.add_parser("init"); p_init.add_argument("--queue-id", default="active-exploration-3d-20260723"); p_init.add_argument("--primary-log", required=True)
    sub.add_parser("status"); sub.add_parser("next")
    p_claim = sub.add_parser("claim"); p_claim.add_argument("item")
    p_complete = sub.add_parser("complete"); p_complete.add_argument("item"); p_complete.add_argument("--status", required=True); p_complete.add_argument("--log", required=True); p_complete.add_argument("--summary")
    p_enqueue = sub.add_parser("enqueue"); p_enqueue.add_argument("json")
    sub.add_parser("verify"); sub.add_parser("resume")
    p_authorize_resume = sub.add_parser("authorize-resume")
    p_authorize_resume.add_argument("--authority", required=True)
    p_authorize_resume.add_argument("--reason", required=True)
    return parser


def main(argv: Iterable[str] | None = None) -> int:
    parser = build_parser(); args = parser.parse_args(list(argv) if argv is not None else None); paths = paths_for(args.root)
    try:
        if args.command == "init": result = command_init(paths, args)
        elif args.command == "status": result = command_status(paths)
        elif args.command == "next": result = command_next(paths)
        elif args.command == "claim": result = command_claim(paths, args.item)
        elif args.command == "complete": result = command_complete(paths, args)
        elif args.command == "enqueue": result = command_enqueue(paths, args.json)
        elif args.command == "verify": result = verify_disk(paths)
        elif args.command == "resume": result = command_resume(paths)
        elif args.command == "authorize-resume": result = command_authorize_resume(paths, args)
        else: raise QueueError(f"unsupported command {args.command}")
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, allow_nan=False))
        return 0
    except QueueError as exc:
        print(json.dumps({"error": str(exc), "command": args.command}, ensure_ascii=True, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
