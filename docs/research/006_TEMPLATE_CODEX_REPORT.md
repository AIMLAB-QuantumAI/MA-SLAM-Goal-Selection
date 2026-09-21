# Codex Final Report Template

Use this structure for active-exploration tasks. Tie every claim to the primary task log and command
evidence.

## 1. Status

State exactly one task status: `PASS`, `PARTIAL`, `BLOCKED`, `FAILED`, `REJECTED`, or `ROLLED_BACK`.
For evidence reviews, also state exactly one verdict: `PASS`, `REVISE`, or `REJECT`.

## 2. Confirmed pre-change problems

List only confirmed problems. Separate source facts, documentation claims, and inference.

## 3. Ownership and scope

State which project-owned and third-party boundaries were touched. Any authorized external-tree
restoration must identify provenance and removed paths exactly.

## 4. Files created, changed, or removed

List every path. Distinguish project runtime, documentation, vendor records, tests, evidence, and
third-party paths.

## 5. Verification commands and evidence

For every command give the exact command, exit status, relevant stdout/stderr, and interpretation.
Include failed and inconclusive diagnostics and explain skipped checks.

## 6. Acceptance criteria

Mark each criterion `PASS`, `FAIL`, or `NOT VERIFIED` with evidence.

## 7. Runtime and external-source statement

State whether project runtime code, third-party runtime source, external configuration, assets, or
maps changed, and whether training, evaluation, simulation, import, or rollout ran.

## 8. Conflicts, unverified facts, and residual risk

Record assumptions, source/document conflicts, missing evidence, provenance/license uncertainty, and
remaining risk. Do not present inference as fact.

## 9. Task log and integrity records

State the exact `docs/research/logs/` primary-log path and confirm the
`docs/research/004_INDEX_TASK_LOG.md` row. List vendor snapshots and raw evidence, or state `None`.

## 10. Recommended next task

Recommend only one independently scoped task and do not begin it.

