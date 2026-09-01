# AGENT_ROSTER — write-ownership by role

**Active roster: 4 roles** (approved revision, 2026-07-21 — supersedes the 9-role draft below).
Write-ownership is exclusive: a role may create/edit/delete files **only** inside its "writes" set.
Everything else is read-only for that role, except the shared append-only files (one appended line at
end-of-file only). Paths use `**` to mean "and everything below".

| ROLE | definition | writes (exclusive) |
|---|---|---|
| **TERRA** | terrain · assets · Isaac backend | `isaac_marl/isaac_marl/active3d/world/**`, `isaac_marl/isaac_marl/active3d/isaac/**`, `isaac_marl/tools/probe_*.py`, `isaac_marl/scripts/view3d.py`, `isaac_marl/configs/active_exploration/robot_spec_3d_v1.json`, `isaac_marl/configs/active_exploration/spawn_registry_3d_v1.json`, `isaac_marl/tests/a3d/test_world_*.py`, `isaac_marl/tests/a3d/test_isaac_*.py`, `docs/agents/logs/TERRA/**` |
| **ENVOY** | environment (sensing · frontier · planner · driving · reward · loop) | `isaac_marl/isaac_marl/active3d/perception/**`, `isaac_marl/isaac_marl/active3d/envs/**`, `isaac_marl/isaac_marl/tasks/active_slam_assign3d/**`, `isaac_marl/scripts/smoke3d.py`, `isaac_marl/tests/a3d/test_perception_*.py`, `isaac_marl/tests/a3d/test_env_*.py`, `docs/agents/logs/ENVOY/**` |
| **PILOT** | policies ×3 (baseline / central / ctde) | `isaac_marl/isaac_marl/active3d/policies/**`, `isaac_marl/configs/active_exploration/baseline3d_*.json`, `isaac_marl/configs/active_exploration/central3d_*.json`, `isaac_marl/configs/active_exploration/ctde3d_*.json`, `isaac_marl/tools/run_baseline3d_*.py`, `isaac_marl/tools/run_central3d_*.py`, `isaac_marl/tools/run_ctde3d_*.py`, `isaac_marl/tools/evaluate_central3d_*.py`, `isaac_marl/tools/evaluate_ctde3d_*.py`, `isaac_marl/tests/a3d/test_policy_*.py`, `docs/agents/logs/PILOT/**` |
| **SCRIBE** | telemetry · figures · evaluation | `isaac_marl/isaac_marl/active3d/telemetry/**`, `isaac_marl/isaac_marl/active3d/evaluation/**`, `isaac_marl/tools/figures/**`, `isaac_marl/tools/eval3d_*.py`, `docs/figures/**`, `isaac_marl/tests/a3d/test_telemetry_*.py`, `isaac_marl/tests/a3d/test_eval3d_*.py`, `docs/agents/logs/SCRIBE/**` |

## Contract ownership

- **C6 (`robot_spec`)** → **TERRA**. Artifact: `robot_spec_3d_v1.json`. *(Contract spec status: see
  `contracts/C6_robot_spec.md` — DRAFT, field-level spec not yet provided.)*
- **C7 (Isaac backend)** → **TERRA**. Implementation: `active3d/isaac/backend.py`. See
  `contracts/C7_isaac_backend.md` (FROZEN v1).
- **C1 (`Decision3DSnapshot`)**, **C2 (env API)**, **C3 (CTDE projection)**, **C4 (telemetry)**,
  **C5 (spawn split)** — frozen interface layer; no single role owns them for casual edits. Changes
  go through a CCR.

## Shared append-only files (append one line at end-of-file; never edit existing rows)

- `docs/agents/STATUS_BOARD.md`
- `docs/agents/BLOCKERS.md`
- `docs/agents/CONTRACT_CHANGE_REQUESTS.md`
- `docs/research/TASK_LOG_INDEX.md`
- `docs/research/EXPERIMENT_LOG.md`

## Notes

- The **contracts** (`docs/agents/contracts/**`) and the shared contract implementation
  (`isaac_marl/isaac_marl/active3d/{contracts,synthetic}.py`, `.../__init__.py`) are the frozen
  interface layer created by the BOOTSTRAP task. Changing them goes through a CCR; no role owns them
  for casual edits.
- **Isaac isolation (C7).** Only `active3d/isaac/**` (TERRA) may import `isaaclab` / `isaacsim` /
  `omni` / `pxr`. ENVOY/PILOT/SCRIBE develop and test against `synthetic.py` +
  `NullIsaacBackend` — no Isaac required.
- Frontier candidate generation is **owned by the env (ENVOY)**, not by a policy role.
- `isaac_marl/isaac_marl/{goal_assignment,learning,evaluation,training,integrations}/**` and
  `isaac_marl/isaac_marl/tasks/active_slam_lowlevel/**` are **existing runtime code — read-only** for
  all 3D roles unless a task explicitly grants write ownership there.
- Log directories for the superseded 9-role draft (`SCOUT, WORLD, PERCEPT, SIM, CENTRAL, CTDE,
  BASELINE, FIGURE, EVAL`) are retained (with `.gitkeep`) for history. **New logs go only in
  `TERRA/ENVOY/PILOT/SCRIBE/BOOTSTRAP`.**

## BOOTSTRAP ownership (snapshot tool)

BOOTSTRAP owns isaac_marl/tools/agent_snapshot.py and docs/agents/snapshots/**.
 TERRA/ENVOY/PILOT/SCRIBE may EXECUTE it but must NOT modify it.

---

## Superseded (9-role draft)

The original bootstrap draft used 9 roles. Retained for history; **not active**. The 4-role roster
above is authoritative.

| ROLE | writes (exclusive) | reads |
|---|---|---|
| SCOUT | `docs/agents/logs/SCOUT/**`, `isaac_marl/tools/probe_*.py` | all |
| WORLD | `isaac_marl/isaac_marl/active3d/world/**`, `isaac_marl/tests/a3d/test_world_*.py` | contracts |
| PERCEPT | `isaac_marl/isaac_marl/active3d/perception/**`, `isaac_marl/tests/a3d/test_perception_*.py` | contracts, world |
| SIM | `isaac_marl/isaac_marl/active3d/envs/**`, `isaac_marl/isaac_marl/tasks/active_slam_assign3d/**`, `isaac_marl/scripts/*3d*.py` | all |
| CENTRAL | `isaac_marl/isaac_marl/active3d/policies/central_q/**`, `isaac_marl/configs/active_exploration/central3d_*.json` | all |
| CTDE | `isaac_marl/isaac_marl/active3d/policies/ctde/**`, `isaac_marl/configs/active_exploration/ctde3d_*.json` | contracts |
| BASELINE | `isaac_marl/isaac_marl/active3d/policies/baseline/**`, `isaac_marl/configs/active_exploration/baseline3d_*.json` | goal_assignment |
| FIGURE | `isaac_marl/isaac_marl/active3d/telemetry/**`, `isaac_marl/tools/figures/**`, `docs/figures/**` | all runs |
| EVAL | `isaac_marl/isaac_marl/active3d/evaluation/**`, `isaac_marl/tools/eval3d_*.py` | all |

## Approved 2026-07-23 orchestration addendum

The direct autonomy authorization adds **ORCHESTRATOR** without changing the four implementation
roles above. ORCHESTRATOR writes only `docs/agents/autonomy/**`,
`docs/agents/logs/ORCHESTRATOR/**`, and `isaac_marl/tools/autonomy/**`, plus its own task evidence
and explicitly authorized append-only governance rows. It may assume TERRA, ENVOY, PILOT, and
SCRIBE sequentially after atomically claiming the corresponding queue item; it gains no ownership
of their runtime paths while acting as ORCHESTRATOR. Parallel writers are forbidden.
