# C3 — CTDE projection

> **STATUS: FROZEN v1** / changes only via a CCR (`../CONTRACT_CHANGE_REQUESTS.md`).
> Reference implementation of the data type + validator:
> `isaac_marl/isaac_marl/active3d/contracts.py` (`CTDEObservation`, `validate_ctde_observation`).
> The `project_ctde` function itself is owned by **CTDE** (`active3d/policies/ctde/**`).

## Interface

```python
def project_ctde(snap: Decision3DSnapshot) -> CTDEObservation: ...
```

`CTDEObservation`:

| field | shape | dtype | meaning |
|---|---|---|---|
| `actor_obs` | `dict[str, Tensor]`, each `(B, OBS_DIM)` | float | per-robot decentralized actor observation |
| `state` | `(B, STATE_DIM)` | float | centralized critic state |
| `action_mask` | `dict[str, Tensor]`, each `(B, K+1)` | bool | per-robot feasible-action mask |

Keys of `actor_obs` and `action_mask` are the per-robot agent ids (e.g. `"robot_0" .. "robot_3"`),
identical key set for both. `OBS_DIM` and `STATE_DIM` are projection design choices (owned by CTDE),
not fixed by this contract.

## Rules

- **Purity / determinism.** `project_ctde` reads **only** the snapshot — no env internals, no global
  state, no RNG. Same input snapshot ⇒ byte-identical output (enforced by test).
- **Action-mask derivation (frozen):** for each robot `r`,
  - `action_mask[r][:, :K] == snap.candidate_valid_mask[:, r, :]`
  - `action_mask[r][:, K] == True`  (IDLE always feasible; see C2)
- **Fair comparison.** CENTRAL (joint-Q) and CTDE must see **exactly the same information** — both
  are functions of the same `Decision3DSnapshot`. `project_ctde` must not add or remove information
  relative to the snapshot; it only re-packs it into per-actor observations + a shared state.

## Validator

`validate_ctde_observation(ctde, snap=None, *, robots=R, candidates=K)` checks: key sets match
between `actor_obs` and `action_mask`; shapes `(B,OBS_DIM)`, `(B,STATE_DIM)`, `(B,K+1)`; masks are
bool; obs/state finite; `action_mask[r][:, K]` all True. If `snap` is given, it additionally verifies
`action_mask[r][:, :K] == snap.candidate_valid_mask[:, r, :]` for every robot.
