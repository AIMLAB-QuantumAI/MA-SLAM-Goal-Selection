# AGENTS.md

Repository-wide instructions for Codex. A more deeply nested `AGENTS.md` takes precedence within
its project-owned subtree.

## Ownership boundaries

- `environment/**` is third-party upstream supplied by another institution. Treat it as immutable
  and read-only. Project agents may inspect, load, import, and execute it when authorized, but must
  not claim authorship.
- `isaac_marl/**` is the project-owned runtime implementation tree.
- `docs/research/**` contains project-owned research governance, reports, and task logs.
- `docs/vendor/**` contains project-owned third-party provenance and integrity records.
- Future training artifacts belong under `runs/active_exploration/**`.
- Future evaluation artifacts belong under `results/active_exploration/**`.

No task may create, modify, rename, or delete a file under `environment/**`. The only exception is a
separately authorized restoration of known project-created contamination with provenance and
byte-integrity evidence, as performed by TASK-001. External files may be read or executed but must
remain attributed to their supplier.

## External integration boundary

Direct runtime imports of the external package must be isolated behind a project-owned adapter under
`isaac_marl/isaac_marl/integrations/rrt_marl_vendor/`. Code outside that adapter must not import
`marl_explore` directly. Do not edit external source to make an interface more convenient.

External imports or execution can write Python bytecode, caches, runs, checkpoints, plots, and
evaluation outputs. Future project runners that touch external code must:

1. use `python -B` when practical and set `PYTHONDONTWRITEBYTECODE=1`;
2. resolve the external root explicitly;
3. keep external maps and assets as read-only inputs;
4. redirect caches, runs, checkpoints, plots, diagnostics, and outputs outside `environment/**`;
5. fail before execution if a mutable output path resolves under `environment/**`; and
6. verify the external-tree hash before and after bounded diagnostics that import or execute it.

Do not place diagnostics, `__pycache__`, caches, checkpoints, plots, logs, or generated outputs under
`environment/**`.

## Frozen research contract

- SLAM is ideal; merged occupancy and robot poses are exact.
- The problem is cooperative multi-robot active exploration.
- The policy produces `U_candidate: (E,R,K)` and `U_idle: (E,R)`.
- The exact matching matrix is `(E,R,K+R)`. Its first `K` columns are shared, exclusive real
  candidates. Its last `R` columns are private IDLE choices; robot `i` may use only `K+i`.
- Any number of robots may idle. Every private IDLE column decodes to the external action `K`.
- The external integer action contract shaped `(E,R)` remains historical compatibility for the
  immutable vendor 2D adapter; it is not the learning execution target after TASK-018.
- Canonical learning after TASK-018 targets Isaac Lab / Isaac Sim / PhysX 3D physical execution
  using the vendor world and robot USDs read-only. The direct user-authorized `TERRA-078_*`
  exception is an explicitly labelled ideal-BFS-path kinematic ablation: it retains the Isaac 3D
  scene and RayCaster sensing but writes planar navigation poses and ignores collision dynamics.
  The direct user-authorized `TERRA-085_*` successor retains the same labelled kinematic execution
  while replacing global-area coverage success/reward with a versioned project-owned all-room
  coverage objective; it is likewise not physical execution.
  It must not be reported as physical execution or compared to physical runs as an algorithm-only
  change. TASK-018 and EXP-004 remain 2D algorithmic evidence only, and the EXP-004 checkpoint is
  not a valid 3D initialization.
- The factorized Q network selects high-level matching columns. Exact matching assigns shared goals.
  Physical variants use the deterministic differential-drive wheel controller; only `TERRA-078_*`
  and its `TERRA-085_*` all-room successor may use the D-055 constant-speed ideal BFS-path
  execution contract.
- A ground-plane 2D occupancy belief derived from Isaac RayCaster 3D returns is permitted; it is not
  a 2D dynamics simulator.
- Preserve the external sequential/autoregressive method as a baseline. The new matching path must
  not depend on robot decision order.
- RRT candidate replacement is a later isolated phase. The learning objective remains open.
- Make one independently testable research change per future task.

## Work discipline

Diagnose before changing. Cite source paths and lines for behavioral findings and separate facts from
inference. Define acceptance criteria before implementation, preserve unrelated behavior, and run
only bounded checks. Never start training, evaluation, simulation, or a rollout unless explicitly
authorized. Record every command with exact exit status and relevant stdout/stderr.

## Mandatory task log

Every task must create exactly one new primary log under `docs/research/logs/`, including partial,
blocked, failed, rejected, and rolled-back work.

- Filename: `TASK-<number>_<slug>_<YYYYMMDD-HHMMSS+offset>.md` or a UTC `Z` form.
- Never overwrite, delete, or rename a primary log.
- Status: exactly one of `PASS`, `PARTIAL`, `BLOCKED`, `FAILED`, `REJECTED`, `ROLLED_BACK`.
- Use `docs/research/TASK_LOG_TEMPLATE.md`; include identity, objective, pre-state, files inspected,
  plan, work, exact command evidence, acceptance criteria, diff/risk, unverified facts/blockers, and
  final result.
- Put large raw evidence under `docs/research/logs/raw/<primary-log-stem>/` with deterministic names.
- Append one row to `docs/research/TASK_LOG_INDEX.md` with task ID, timestamp, status, objective, log
  path, and runtime-code change status.
- A task without both its primary log and index row is incomplete and must be `BLOCKED` or `FAILED`.
- State the exact primary-log path in the final response.

## Repository skills and canonical records

Use the focused skills under `.agents/skills/` when applicable:

- `active-exploration-readonly-audit`
- `active-exploration-single-change`
- `active-exploration-evidence-review`

Read `docs/research/PROJECT_SCOPE.md`, `docs/research/DECISIONS.md`, and
`docs/vendor/THIRD_PARTY_ENVIRONMENT.md` before active-exploration research work.
