---
name: active-exploration-evidence-review
description: Review an active-exploration change and issue one evidence-based verdict.
---

# Review active-exploration evidence

Read both applicable `AGENTS.md` files, the canonical research scope and decisions, the proposed diff,
the implementation task log, and referenced command output. Review what the evidence demonstrates,
not what the author intended.

Separate facts from inference. Check scope, frozen decisions, acceptance criteria, changed files,
commands, exit statuses, relevant stdout/stderr, negative tests, residual risk, and runtime-file
scope. Reject unsupported claims and request the specific missing evidence needed to decide them. An
implementation cannot receive `PASS` when its mandatory primary task log or index row is absent.

Treat `environment/**` as immutable third-party upstream. Reject work that modifies it without
separate explicit restoration authorization. Reject a run that creates bytecode, caches,
checkpoints, plots, diagnostics, or other output under `environment/**`. For work that imports or
executes the external environment, require explicit path isolation, output redirection, and matching
external-tree hashes before and after the bounded run.

Issue exactly one review verdict: `PASS`, `REVISE`, or `REJECT`. Do not implement fixes during the
review.

Create exactly one new review-task primary log under
`docs/research/logs/`, even when evidence is missing or review is blocked. Name
it `TASK-<number>_<slug>_<YYYYMMDD-HHMMSS+offset>.md` (or use `Z`) and never overwrite, delete, or
rename it. Use exactly one task status: `PASS`, `PARTIAL`, `BLOCKED`, `FAILED`, `REJECTED`, or
`ROLLED_BACK`, while stating the review verdict separately. Include identity, objective, pre-state,
files inspected, plan, work performed, exact commands/evidence with exit status and relevant
stdout/stderr, acceptance criteria, diff/risk, unverified facts/blockers, and final result. Put large
raw evidence under `docs/research/logs/raw/<primary-log-stem>/` with deterministic filenames. Append
task ID, timestamp, status, objective, log path, and runtime-change status to
`docs/research/TASK_LOG_INDEX.md`. Treat a missing review log or index row as `BLOCKED` or `FAILED`.

Report findings by severity, required evidence, the single verdict, and the exact review-log path.
