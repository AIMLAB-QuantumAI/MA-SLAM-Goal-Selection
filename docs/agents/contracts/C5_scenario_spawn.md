# C5 — Scenario spawn sources & split discipline

> **STATUS: FROZEN v1** / changes only via a CCR (`../CONTRACT_CHANGE_REQUESTS.md`).

## Read-only inputs (never modify)

| file | contents |
|---|---|
| `isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v2.json` | **240 training** + **60 validation** scenarios (1200 spawn coordinates total) |
| `isaac_marl/configs/active_exploration/fixed_map_spawn_suite_v1.json` | **16 held-out** evaluation scenarios |

Both files are **read-only**. Do not edit, reorder, or regenerate them.

## 3D re-validation output (the only writable spawn artifact)

Any 3D re-validation of spawn reachability (e.g. re-checking that spawns land on the
`floor_with_holes` slab / are BFS-reachable in the 3D world) is written **only** to a new file:

```
isaac_marl/configs/active_exploration/spawn_registry_3d_v1.json
```

Never write 3D re-validation results back into the two source files above.

## Split discipline (frozen)

- **Training** uses the **240 training** scenarios only.
- **Model selection** uses the **60 validation** scenarios only.
- **Final reporting** uses the **16 held-out** scenarios only.

No leakage across these sets. A run's `run_manifest.json` records which set it used via `split_id`
(C4).

## Known facts (measured, for reference — do not re-encode as assumptions)

- The 2D map `environment/rrt_marl/map_pohang_open.pgm` is P2 ASCII `521×361`, res `0.05`, origin
  `(-13,-10)`. Canonical spawn `(8.0, 0.0)` yields BFS-reachable free area ≈ `233.14 m²`.
- Some raw-free pixels are **not** spawn-BFS-reachable — e.g. atrium center `(0,-0.7)`, left stair
  `(-10.1, 5.0)`, right stair `(10.1, 5.2)` are `free(255)` in the raw PGM but BFS-unreachable from
  the canonical spawn. Reachability, not raw pixel color, is authoritative.
- All 1200 split-v2 spawn coordinates land on the 3D `floor_with_holes` slab (0 dropped).
- The 3D world SDF (`Deploy/tesla_assets/worlds/tesla_world_ketg_4`, rebuilt by `world_sdf.py`)
  parses to **221 boxes / 37 models**, bounds `x[-12.17, 12.24] y[-9.201, 7.595] z[-3.375, 3.125]`.
