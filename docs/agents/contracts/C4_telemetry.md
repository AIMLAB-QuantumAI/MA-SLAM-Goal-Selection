# C4 — Telemetry & run layout

> **STATUS: FROZEN v1** / changes only via a CCR (`../CONTRACT_CHANGE_REQUESTS.md`).
> Owned by **FIGURE** (`active3d/telemetry/**`) for writers; every role reads it.

## Directory layout

```
runs/active_exploration_3d/<exp>/<RUN_ID>/
  run_manifest.json
  metrics.jsonl
  episodes.jsonl
  frames/            # optional per-frame captures
  checkpoints/       # policy checkpoints for this run
results/active_exploration_3d/<exp>/<RUN_ID>/   # post-processed results
docs/figures/<exp>/                              # generated figures
```

- `<exp>` = experiment id (e.g. `central3d_smoke`, `ctde3d_v1`).
- `<RUN_ID>` = unique run id (timestamp + short tag).

**Hard rule.** No telemetry artifact may resolve to a path under `environment/**`. A writer must
**fail before writing** if the resolved output path lies inside the vendor tree.
`runs/`, `results/`, `checkpoints/` are otherwise append-style outputs and must never be deleted,
moved, or overwritten by an agent task.

## `run_manifest.json` — required keys

`run_id`, `experiment_id`, `role`, `git_sha` (or `null` if the tree is not a git repo),
`config_path`, `config_sha256`, `seed_roles`, `device`, `world_sdf_sha256`, `split_id`,
`contract_versions`.

- `seed_roles` — mapping of named RNG roles to their seeds (e.g. `{"env": ..., "policy": ...}`).
- `world_sdf_sha256` — hash of the SDF world source used to build the 3D world.
- `split_id` — which C5 spawn split/suite this run used.
- `contract_versions` — e.g. `{"C1": "v1", "C2": "v1", "C3": "v1", "C4": "v1", "C5": "v1"}`.

## `metrics.jsonl` — one JSON object per line

`{"t": int, "kind": "decision" | "update", ...}` — `t` is a monotonic counter; `kind` distinguishes
per-decision telemetry from per-optimizer-update telemetry. Extra keys are allowed.

## `episodes.jsonl` — one JSON object per line

```json
{"episode": int, "scenario_id": str, "decisions": int, "final_coverage": float,
 "team_return": float, "distance": float, "collision_events": int,
 "idle_selections": int, "duplicate_selections": int, "end_reason": str}
```
