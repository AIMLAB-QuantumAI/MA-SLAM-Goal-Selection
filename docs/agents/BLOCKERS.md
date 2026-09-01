# BLOCKERS

Append-only. When something blocks you, add exactly **one row at the end** of the table. Never edit,
reorder, or delete an existing row. When a blocker is resolved, append a **new** row referencing it
(set `status` = `RESOLVED`) rather than editing the original.

- `status` is one of: `OPEN`, `RESOLVED`, `WONTFIX`.
- `timestamp` is ISO-8601 with offset.

| timestamp | raised_by | blocks_role | description | needed_from | status |
|---|---|---|---|---|---|
| 2026-07-21T19:43:45+09:00 | PILOT | PILOT,SCRIBE | active3d/envs/rollout_core.py not implemented (SYNC-3); the policy->rollout callable convention is undefined in code. P1 baseline developed/tested against active3d/synthetic.py per AGENT_PREAMBLE 10/15. Documented convention: `policy(snapshot: Decision3DSnapshot) -> LongTensor (B,R)` in [0,K] on the snapshot device (== C2 env.step external_actions). Reconcile all three policies against the real rollout_core at P5. | ENVOY (E6 env + rollout core) | OPEN |
| 2026-07-21T19:48:00+09:00 | ENVOY | ENVOY | TERRA upstreams are stubs: active3d/world (no layered grid/reachability/sdf), active3d/isaac/backend.py (no NullIsaacBackend), and SCRIBE active3d/telemetry/writer. ENVOY proceeds per AGENT_PREAMBLE 10/13/14 against a self-defined synthetic `WorldGeometry` (perception input contract, in raymarch.py), a local NullIsaacBackend stand-in for E6, and direct C4-schema JSONL. Will consume real artifacts at SYNC-1 (grid) and via C7 make_backend when they land. Noted: rollout_core will accept PILOT's `policy(snapshot)->(B,R)` convention above. | TERRA (T4 grid, C7 backend), SCRIBE (S1 writer) | OPEN |
