# Task Log Template

Copy this template into exactly one new primary log per task. Do not edit a previous task's log.

## 1. Identity

- Task ID:
- Slug:
- Start timestamp:
- End timestamp:
- Status: `PASS | PARTIAL | BLOCKED | FAILED | REJECTED | ROLLED_BACK`
- Actor:
- Repository root:
- Ownership scope:

## 2. Objective

State the authorized outcome and explicit non-goals.

## 3. Pre-state

Record repository state, relevant file existence/hashes, working-tree state when Git is available,
ownership boundaries, external-tree fingerprint when applicable, and known constraints before edits.

## 4. Files inspected

List every file inspected and why. Mark source facts separately from documentation claims.

## 5. Plan

List bounded steps and acceptance criteria established before implementation.

## 6. Work performed

Describe created, changed, rejected, rolled-back, or intentionally untouched work. Do not omit failed
attempts.

## 7. Commands and evidence

For each command record, in order:

### Command N

```text
<exact command>
```

- Exit status:
- Relevant stdout:

```text
<stdout or None>
```

- Relevant stderr:

```text
<stderr or None>
```

- Interpretation:

Reference large raw output under `logs/raw/<primary-log-stem>/` instead of embedding it.

## 8. Acceptance criteria results

| Criterion | Result (`PASS`, `FAIL`, `NOT VERIFIED`) | Evidence |
|---|---|---|

## 9. Diff and risk summary

List all created, changed, moved, and removed files; project-runtime and third-party status;
compatibility impact; and residual risk. Include Git diff checks when available, or the complete
changed-file manifest and relevant fingerprints when it is not.

## 10. Unverified facts and blockers

List assumptions, unavailable tools, skipped checks, unresolved conflicts, and blockers. Write
`None` only when evidence supports it.

## 11. Final result

State the final status, concise outcome, exact primary-log path, index-row state, and raw-evidence
paths or `None`.
