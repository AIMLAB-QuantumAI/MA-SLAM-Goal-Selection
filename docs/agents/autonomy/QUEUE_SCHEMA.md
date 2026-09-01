# Persistent queue schema

Schema version: `active-exploration-autonomy-v1`

`queue.json` is the canonical atomic item projection. `events.jsonl` is the append-only source of
history, with a SHA-256 chain over canonical JSON event bodies. `state.json` is an atomically
replaced operational projection. The ledger uses UTF-8, sorted-key JSON and UTC timestamps.

## Queue item

Every item contains exactly these required fields:

| Field | Type | Meaning |
|---|---|---|
| `id`, `task_id`, `title`, `active_role`, `single_change` | string | Stable identity, role, and one-change boundary. |
| `priority` | integer | Lower values run first. |
| `status` | enum | `PLANNED`, `READY`, `RUNNING`, `PASS`, `PARTIAL`, `BLOCKED`, `FAILED`, `SUPERSEDED`, or `COMPLETE`. |
| `depends_on` | string array | Every dependency must exist and be `PASS` before the item is `READY`. |
| `attempt`, `max_attempts` | non-negative / positive integer | Claim count and item limit. |
| `preconditions`, `acceptance_criteria`, `authorized_paths`, `commands`, `expected_artifacts` | string arrays | Frozen execution envelope and evidence. |
| `on_pass`, `on_partial`, `on_failure` | object, array, or string | Explicit transition/enqueue policy. |
| `result_log` | null or string | Existing repository-relative immutable primary log after classification. |
| `result_summary` | null, string, or object | Evidence-based outcome, never a fabricated pass. |

An authorized path may not be `environment` or resolve below `environment/**`.

## State projection

`state.json` contains the required fields `queue_id`, `active_item_id`, `active_role`,
`last_completed_item_id`, `last_event_sha256`, `heartbeat_utc`, `process_id`, `host`,
`terminal_status`, and `hard_blocker`. It also records schema version, queue/event byte hashes, and
event count so stale-lock recovery can be conservative.

## Events and recovery

Each event has `schema_version`, monotonic `seq`, `timestamp_utc`, `event`, `item_id`, `payload`,
`previous_event_sha256`, and `event_sha256`. The last field is the SHA-256 of the canonical event
without that field. Existing lines are never edited.

`QUEUE_RESUMED` is the only transition from `BLOCKED` back to `ACTIVE`. It requires an inactive
queue with a recorded hard blocker, and its payload records non-empty `authority`, non-empty
`reason`, and the exact `previous_hard_blocker`. Replay verifies that blocker before clearing the
terminal projection. `COMPLETE` is never resumable.

The lock is acquired by exclusive file creation at `locks/queue.lock`. A live local PID or an
unverifiable remote-host lock is refused. A stale local lock may be removed only if its PID is
absent and the current queue hash, events-file hash, event chain, and state projection agree. An
interrupted inconsistent transaction is a hard stop until it can be reconstructed from complete
events without guessing.

Only `AUTO-999` may set the queue's terminal status to `COMPLETE`.
