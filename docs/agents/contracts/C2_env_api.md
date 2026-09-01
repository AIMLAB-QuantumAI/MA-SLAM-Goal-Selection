# C2 — `ActiveExploration3DEnv` API

> **STATUS: FROZEN v1** / changes only via a CCR (`../CONTRACT_CHANGE_REQUESTS.md`).
> Reference implementation of the data types: `isaac_marl/isaac_marl/active3d/contracts.py`
> (`Decision3DStepResult`, `ActiveExploration3DEnvProtocol`, `REQUIRED_METRIC_KEYS`,
> `validate_step_result`). The env class itself is owned by **SIM** (`active3d/envs/**`).

## Interface

```python
class ActiveExploration3DEnv:
    def reset(self, scenario_ids) -> Decision3DSnapshot: ...
    def step(self, external_actions) -> tuple[Decision3DSnapshot, Decision3DStepResult]: ...
```

- `reset(scenario_ids)` selects the spawn scenarios for the `B` parallel environments (see C5) and
  returns the initial `Decision3DSnapshot` (C1).
- `step(external_actions)` takes `external_actions` of shape `(B, R)`, dtype `int64`, each value in
  `[0, K]` where **`K` = IDLE**. It returns `(next_snapshot, step_result)`.

## `Decision3DStepResult`

| field | shape | dtype | meaning |
|---|---|---|---|
| `reward_per_robot` | `(B,R)` | float32 | per-robot reward for the step |
| `terminated` | `(B,)` | bool | episode ended by task condition (e.g. coverage reached) |
| `truncated` | `(B,)` | bool | episode ended by time/step budget |
| `metrics` | `dict[str, Tensor]` | — | required keys below |

### Required `metrics` keys

`coverage`, `delta_area`, `distance_per_robot`, `collision_per_robot`,
`invalid_selection_per_robot`, `idle_per_robot`, `round_time`, `layer_of_robot`.

(Per-robot metrics are shaped `(B,R)`; scalar/per-env metrics are shaped `(B,)`. `layer_of_robot` is
`(B,R)`.) Additional metrics may be included, but the required keys must always be present.

## Rules

- **Action `K` = IDLE.** The IDLE action is always available for every robot. This preserves vendor
  contract **D-010** in 3D and guarantees every decision is feasible (see C1 §Invariant 8).
- **No auto-reset.** Even when `terminated`/`truncated` is true, the returned `Decision3DSnapshot`
  must be the **terminal** state; the environment must **not** silently roll into the next episode.
  The next episode begins **only** on an explicit `reset(...)`.
  - *Rationale.* The 2D vendor env auto-resets, but auto-reset corrupts CTDE's GAE bootstrap (the
    value target at the boundary would blend two episodes). The 3D env forbids auto-reset so the
    same snapshot stream is correct for both CENTRAL and CTDE.
- **Determinism of shapes.** `reset`/`step` always return C1-valid snapshots
  (`validate_decision3d_snapshot` must pass) and C2-valid step results
  (`validate_step_result` must pass).
