---
name: active-exploration-single-change
description: Implement one approved active-exploration research change with bounded evidence.
---

# Implement one active-exploration change

Read both applicable `AGENTS.md` files, `docs/research/PROJECT_SCOPE.md`, and
`docs/research/DECISIONS.md`. Confirm that the request authorizes exactly one independent, testable
research change.

Treat `environment/**` as immutable third-party upstream. Write implementation only under the
project-owned tree and write reports or diagnostics outside `environment/**`. Do not edit external
source to make an interface convenient. Isolate any future external import behind the project-owned
adapter and check bytecode, cache, checkpoint, run, plot, and output paths before execution.

Write acceptance criteria and a bounded verification plan before editing. Inspect the smallest source
surface that controls the behavior. Preserve unrelated behavior, the frozen Phase A boundaries, and
the sequential/autoregressive baseline. Do not bundle cleanup, refactoring, candidate generation,
reward changes, learning-objective changes, and matching changes.

Apply only the approved change. Run bounded diagnostics proportional to risk; do not start training
or an environment rollout unless the user explicitly authorizes it. Record every command verbatim
with exit status and relevant stdout/stderr, including failed checks and rollback evidence.

For an authorized diagnostic that imports or executes external code, use `python -B` when practical,
set `PYTHONDONTWRITEBYTECODE=1`, redirect every mutable path outside `environment/**`, and compare
the external-tree hash before and after. Fail before execution if an output resolves under the
external tree.

Create exactly one new primary log under `docs/research/logs/`, including failed
or rolled-back work. Name it `TASK-<number>_<slug>_<YYYYMMDD-HHMMSS+offset>.md` (or use `Z`) and
never overwrite, delete, or rename it. Use exactly one status: `PASS`, `PARTIAL`, `BLOCKED`,
`FAILED`, `REJECTED`, or `ROLLED_BACK`. Include identity, objective, pre-state, files inspected,
plan, work performed, exact commands/evidence with exit status and relevant stdout/stderr,
acceptance criteria, diff/risk, unverified facts/blockers, and final result. Store large raw output
under `docs/research/logs/raw/<primary-log-stem>/` with deterministic names. Append task ID,
timestamp, status, objective, log path, and runtime-change status to
`docs/research/TASK_LOG_INDEX.md`. A missing log or index row makes the task `BLOCKED` or `FAILED`.

Report the acceptance-criteria result, changed files, residual risk, skipped or unavailable checks,
runtime-code modification status, and the exact primary-log path.
