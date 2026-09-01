# docs/agents/ — multi-agent workspace

This repository is worked on by **several Claude Code instances in parallel**. This directory is the
coordination layer that keeps those instances from colliding and keeps the interface contracts
authoritative. Read it before you touch anything.

## Mandatory reading before any work

Every agent, at the start of every task, reads **all** of:

1. [`AGENT_PREAMBLE.md`](AGENT_PREAMBLE.md) — the common rules (ownership, logging, safety, stop conditions).
2. [`AGENT_ROSTER.md`](AGENT_ROSTER.md) — who owns which paths for **writing**.
3. [`STATUS_BOARD.md`](STATUS_BOARD.md) — what is in progress / blocked / done.
4. The relevant [`contracts/`](contracts/) documents for your role.

## Core rules (the short version — full text in `AGENT_PREAMBLE.md`)

- **Contracts are authority.** The documents in [`contracts/`](contracts/) (C1–C5) are **FROZEN**.
  You may not change a contract on your own. If you believe a contract must change, **append** a row
  to [`CONTRACT_CHANGE_REQUESTS.md`](CONTRACT_CHANGE_REQUESTS.md) and **stop** — do not proceed on
  work that depends on the contract until the CCR is `APPROVED`.
- **Write only what you own.** Each role has an exclusive write-ownership set in
  [`AGENT_ROSTER.md`](AGENT_ROSTER.md). Do not create, edit, or delete files outside your own set.
- **Shared files are append-only.** The shared coordination files
  ([`STATUS_BOARD.md`](STATUS_BOARD.md), [`BLOCKERS.md`](BLOCKERS.md),
  [`CONTRACT_CHANGE_REQUESTS.md`](CONTRACT_CHANGE_REQUESTS.md), and
  `docs/research/TASK_LOG_INDEX.md`, `docs/research/EXPERIMENT_LOG.md`) receive **one appended line
  at the end of the file only**. Never edit, reorder, or delete an existing row.
- **`environment/**` is a read-only third-party vendor.** Never create, edit, or delete anything under it.
- **Upstream not ready? Do not stall.** Develop and test against
  [`isaac_marl/isaac_marl/active3d/synthetic.py`](../../isaac_marl/isaac_marl/active3d/synthetic.py),
  which produces contract-valid fake tensors so downstream work proceeds without upstream modules.

## Directory map

```
docs/agents/
  README.md                       # this file
  AGENT_PREAMBLE.md               # common rules every agent follows
  AGENT_ROSTER.md                 # write-ownership table by ROLE
  STATUS_BOARD.md                 # append-only status ledger
  BLOCKERS.md                     # append-only blocker ledger
  CONTRACT_CHANGE_REQUESTS.md     # append-only CCR ledger (gate on contract changes)
  contracts/                      # C1..C5 FROZEN interface contracts (authoritative)
    C1_decision_snapshot.md
    C2_env_api.md
    C3_ctde_projection.md
    C4_telemetry.md
    C5_scenario_spawn.md
  logs/<ROLE>/<YYYY-MM-DD_HHMM>_<task>.md   # per-task work logs, one per role
```

## The 3D stack this coordinates

The parallel work builds `isaac_marl/isaac_marl/active3d/` — an Isaac Lab 3D active-exploration
stack that implements **two policy paths on one shared observation** (`Decision3DSnapshot`, C1):

- **CENTRAL** — centralized exact-matching joint-Q (the research-active path from the 2D vendor,
  lifted to 3D).
- **CTDE** — decentralized centralized-training / decentralized-execution actors.

Frontier candidate generation is a **centralized module owned by the env** (not a policy). Training
uses one fixed map; only spawns vary (split v2: 240 train / 60 val; held-out suite: 16). See the
contracts for the exact data shapes and rules.

## Roles (active roster: 4)

See [`AGENT_ROSTER.md`](AGENT_ROSTER.md) for exact write-ownership.

- **TERRA** — terrain, assets, Isaac backend (owns C6 robot_spec, C7 Isaac backend).
- **ENVOY** — environment: sensing, frontier, planner, driving, reward, rollout loop.
- **PILOT** — the three policies: baseline / central joint-Q / CTDE.
- **SCRIBE** — telemetry, figures, evaluation.

## SYNC points (cross-role handoffs)

Until a producer's real artifact lands, downstream roles work against `synthetic.py` +
`NullIsaacBackend` (C7). When a downstream role **switches from the stand-in to the real artifact**,
it appends a `SYNC-n consumed` row to [`STATUS_BOARD.md`](STATUS_BOARD.md) (see AGENT_PREAMBLE §15).

| SYNC | trigger (producer task done) | effect (consumers switch to real) |
|---|---|---|
| SYNC-0 | SCRIBE **S1** telemetry writer done | everyone drops the telemetry fallback |
| SYNC-1 | TERRA **T4** layered grid done | ENVOY uses the real grid |
| SYNC-2 | ENVOY **E4** snapshot builder done | PILOT uses the real `Decision3DSnapshot` |
| SYNC-3 | ENVOY **E6** env + rollout core done | PILOT/SCRIBE use the real rollout |
| SYNC-4 | TERRA **T3 + T6** done | SCRIBE renders real USD frames |
| SYNC-5 | PILOT **P1** baseline done | SCRIBE starts E3-01 / E3-02 |
