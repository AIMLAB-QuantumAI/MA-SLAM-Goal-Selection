# AGENT_PREAMBLE — common rules for every agent

Read this in full before starting any task. These rules apply to **all** roles. They exist so that
many Claude Code instances can work in parallel without corrupting each other's work, the vendor
environment, or the research checkpoints.

## 0. Before you start

1. Read [`README.md`](README.md), this file, [`AGENT_ROSTER.md`](AGENT_ROSTER.md), and
   [`STATUS_BOARD.md`](STATUS_BOARD.md) in full. Read the [`contracts/`](contracts/) for your role.
2. This repo is **git-free** (user decision, 2026-07-21). Instead of `git status`, record a starting
   snapshot reference in your log: run
   `python isaac_marl/tools/agent_snapshot.py diff --against-latest --role <ROLE>`
   (or `... capture --label <ROLE>_start` if no baseline exists yet) and record the summary.
   Preserve any unrelated pre-existing changes — never revert or overwrite work you did not create.
3. Create your task log **first**, before doing the work:
   `docs/agents/logs/<ROLE>/<YYYY-MM-DD_HHMM>_<task>.md`, and keep updating it as you go.

## 1. Task logging (mandatory)

Your log is created at the start and updated throughout. It must contain, at minimum:

- **Purpose** — what this task is and why.
- **Start-of-task snapshot state** — the `diff --against-latest` (or `capture`) output from §0.2, verbatim.
- **Files read** — every file you inspected.
- **Certain facts / assumptions / unverifiable** — clearly separated. Never present an assumption as
  a verified fact.
- **Files modified and why** — one line per file.
- **Commands run and their results** — including **failures**, verbatim enough to reproduce.
- **End-of-task `diff --against-latest --role <ROLE>`** — the ADDED/MODIFIED/DELETED summary (the
  git-diff-stat replacement), or the reason it could not be produced.
- **Success-criteria check** — did you meet each stated criterion? yes/no per item.
- **Remaining uncertainty** — what you could not verify.
- **Recommended next task** — the natural follow-on.

## 2. One task = one logical change

Keep each task to a single coherent change. Do not bundle unrelated edits. Record the change as a
snapshot diff at the end (see §8).

## 3. Ownership and shared files

- **Write only what your role owns** (see [`AGENT_ROSTER.md`](AGENT_ROSTER.md)). Do not create,
  edit, or delete files outside your write-ownership set.
- **Shared files are append-only.** For `STATUS_BOARD.md`, `BLOCKERS.md`,
  `CONTRACT_CHANGE_REQUESTS.md`, `docs/research/TASK_LOG_INDEX.md`, and
  `docs/research/EXPERIMENT_LOG.md`: append exactly one line at the **end** of the file. Never edit,
  reorder, or delete an existing row.

## 4. `environment/**` is a read-only vendor

- Never create, edit, or delete anything under `environment/**`. It is an immutable third-party
  environment (see `docs/vendor/THIRD_PARTY_ENVIRONMENT.md`).
- Run vendor code with byte-compilation disabled: set `PYTHONDONTWRITEBYTECODE=1` and invoke
  `python -B ...` so no `.pyc` files are written into the vendor tree.
- Before and after any external/vendor execution, compare a tree hash of `environment/**` to confirm
  you changed nothing.

## 5. No long training

- Long training / long evaluation / interactive Isaac Sim sessions are **forbidden** in an agent task.
- Allowed verification only: `python -m py_compile`, `python -m compileall`,
  `pytest <specific test file>`, `--help` invocations, a single-episode-or-less smoke run, and short
  `--num-envs 1..4` runs.
- If a long run is genuinely required, **propose the exact command and stop** — do not launch it.

## 6. Read-only artifact directories

Treat these as **read-only** — never delete, move, or overwrite:
`checkpoints/`, `data/`, `datasets/`, `logs/`, `runs/`, `results/`, `wandb/`,
`docs/research/logs/**`.

## 7. Dependencies

- Do not modify dependency files (`requirements.txt`, `pyproject.toml`, `setup.py`, `setup.cfg`,
  lockfiles). If a new package is genuinely needed, report the need and the reason, and **stop**.

## 8. Snapshot & rollback (no git)

- This repo does **not** use git (user decision, 2026-07-21). Do **not** run `git init` or any git
  command — there is nothing to commit, and a stray `.git` would confuse the other agents.
- Before finishing, run
  `python isaac_marl/tools/agent_snapshot.py diff --against-latest --role <ROLE>` and record the
  ADDED/MODIFIED/DELETED summary in your log. If it reports an **OWNERSHIP VIOLATION** (exit code 2),
  you edited a file outside your role's ownership set — stop and fix it before appending to the
  STATUS_BOARD.
- Point-in-time backups: `python isaac_marl/tools/agent_snapshot.py backup --label <name>` writes a
  new `backups/<UTC>_<label>/`. Existing backups are never touched; the tool is read-only apart from
  those copies and never deletes anything.
- `isaac_marl/tools/agent_snapshot.py` and `docs/agents/snapshots/**` are owned by **BOOTSTRAP** —
  execute the tool but do not modify it.

## 9. Contract discipline

- The [`contracts/`](contracts/) documents (C1–C5) are **FROZEN**. Treat them as authoritative and
  immutable.
- If your work would require violating or changing a contract, **append** a row to
  [`CONTRACT_CHANGE_REQUESTS.md`](CONTRACT_CHANGE_REQUESTS.md) describing the change and its
  downstream impact, then **stop and report**. Do not proceed on contract-dependent work while an
  `OPEN` CCR touches a contract you depend on.

## 10. Upstream not ready → keep moving with synthetic data

If a module you depend on is unfinished, **do not stall**. Use
`isaac_marl/isaac_marl/active3d/synthetic.py`, which emits contract-valid fake tensors
(`Decision3DSnapshot`, step results, CTDE observations, external actions). Develop and test your
component against synthetic data, and note in your log that you did so.

## 11. On finishing

- Append exactly one line to [`STATUS_BOARD.md`](STATUS_BOARD.md) (the append-only row format is
  documented in that file).
- Finalize your task log (§1), including the success-criteria check and recommended next task.

## 12. Context compaction — preserve these

If your context is compacted mid-task, the summary **must** preserve: modified files, commands run,
failures observed, unresolved uncertainty, next steps, your `.md` log path, and any
contract/checkpoint-related decisions. These survive compaction; incidental narration does not.

## 13. Telemetry fallback

If `isaac_marl/isaac_marl/active3d/telemetry/writer.py` is still a stub, **do not block** — write
telemetry yourself by appending to the files directly, following the **C4** JSONL schema exactly
(`../agents/contracts/C4_telemetry.md`). When SCRIBE's writer lands, swap to it. **Never change the
schema on your own** — the JSONL keys are contract C4.

## 14. Upstream not ready → keep moving (do not stall)

Reiterating and extending §10: when an upstream module is unfinished, continue development against
`isaac_marl/isaac_marl/active3d/synthetic.py` (contract-valid fake tensors) **and**
`NullIsaacBackend` (contract C7 — a no-op Isaac backend, so no Isaac install is needed). Do not stop.
**Append** the unmet dependency as a row in [`BLOCKERS.md`](BLOCKERS.md) so it is visible, then keep
working with the synthetic/null stand-ins.

## 15. SYNC points

When your task **starts actually consuming another role's real artifact** (i.e. you stop using the
synthetic/null stand-in for that dependency and switch to the real thing), **append** one row to
[`STATUS_BOARD.md`](STATUS_BOARD.md) with the marker `SYNC-n consumed` (see the SYNC table in
[`README.md`](README.md) for the numbered sync points). This makes cross-role handoffs auditable.
