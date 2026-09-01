---
name: active-exploration-readonly-audit
description: Audit external active-exploration interfaces read-only and record project-owned evidence.
---

# Run a read-only active-exploration audit

Read the root and `isaac_marl/AGENTS.md`, `docs/research/PROJECT_SCOPE.md`, and
`docs/research/DECISIONS.md` first.

Define the audit question and evidence boundary. Inspect source only as needed. Cite every behavioral
finding with a repository-relative file path and line number, and distinguish observed facts from
inference. Record inconsistencies between source, comments, and design documents without resolving
them in code.

Treat `environment/**` as immutable third-party upstream. Do not write reports, diagnostics,
bytecode, caches, checkpoints, or outputs there. Do not edit runtime code, configuration, launchers,
assets, or generated outputs. Do not run training or an environment rollout. The audit may create
its requested project-owned report plus its mandatory log and index row; implement nothing.

If a bounded audit imports or executes external code, verify its filesystem-write risks first. Use
`python -B` when practical with `PYTHONDONTWRITEBYTECODE=1`, redirect mutable paths outside
`environment/**`, and hash the external tree before and after execution. Stop if isolation cannot be
proved.

Create exactly one new primary log under `docs/research/logs/` even when the
audit is partial or blocked. Name it
`TASK-<number>_<slug>_<YYYYMMDD-HHMMSS+offset>.md` (or use `Z`) and never overwrite, delete, or
rename it. Use exactly one status: `PASS`, `PARTIAL`, `BLOCKED`, `FAILED`, `REJECTED`, or
`ROLLED_BACK`. Include identity, objective, pre-state, files inspected, plan, work performed, exact
commands/evidence with exit status and relevant stdout/stderr, acceptance criteria, diff/risk,
unverified facts/blockers, and final result. Put large raw evidence under
`docs/research/logs/raw/<primary-log-stem>/` with deterministic names. Append task ID, timestamp,
status, objective, log path, and runtime-change status to `docs/research/TASK_LOG_INDEX.md`. Treat a
missing log or index row as `BLOCKED` or `FAILED`.

Report confirmed findings, uncertainties, contradictions, skipped checks, and the exact primary-log
path. Do not recommend an implementation until the audit evidence supports a separately scoped
single-change task.
