# CONTRACT_CHANGE_REQUESTS (CCR)

The contracts in [`contracts/`](contracts/) (C1–C5) are **FROZEN**. To change one, append exactly
**one row at the end** of the table and **stop** — do not proceed on any work that depends on the
affected contract until a maintainer sets its `status` to `APPROVED` (or `REJECTED`). Never edit,
reorder, or delete an existing row.

**Gate rule:** while any row for a contract has `status = OPEN`, every task that depends on that
contract is halted. Only `APPROVED` unblocks the change; `REJECTED` means keep the frozen contract.

- `contract_id` is one of `C1`..`C5` (optionally with a field, e.g. `C1:pair_features`).
- `status` is one of: `OPEN`, `APPROVED`, `REJECTED`.
- `timestamp` is ISO-8601 with offset.

| timestamp | role | contract_id | current | proposed | reason | downstream_impact | status |
|---|---|---|---|---|---|---|---|
| 2026-07-23T02:49:44+09:00 | ORCHESTRATOR | C7 | v1 render-only backend with kinematic pose reflection | v2 wheel-driven PhysX backend with articulation reset, explicit wheel commands/state, contacts, RayCaster, RGB capture, and no post-reset navigation root writes | Direct user approval resolves the physical-execution conflict while preserving v1 as history | All new 3D qualification, learning, validation, and held-out evaluation use C7 v2; NullIsaacBackend remains CPU-test-only | APPROVED |
