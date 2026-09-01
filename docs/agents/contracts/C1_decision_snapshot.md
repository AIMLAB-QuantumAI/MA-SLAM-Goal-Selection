# C1 — `Decision3DSnapshot`

> **STATUS: FROZEN v1** / changes only via a CCR (`../CONTRACT_CHANGE_REQUESTS.md`).
> Reference implementation: `isaac_marl/isaac_marl/active3d/contracts.py`
> (`Decision3DSnapshot`, `validate_decision3d_snapshot`).

`Decision3DSnapshot` is the **single shared observation** that both the centralized joint-Q
(CENTRAL) and the decentralized CTDE path consume. It is produced by the 3D env (SIM) and validated
before use. It is a deliberate **superset** of the vendor `CandidateDecisionSnapshot` (see §5).

## Constants (frozen)

| name | value | meaning |
|---|---|---|
| `R` | `4` | robots per environment |
| `K` | `32` | candidate slots (frontier centroids); action `K` = IDLE |
| `H` = `W` | `128` | occupancy map height/width (cells) |
| `CELL3D` | `0.20` m | 3D occupancy cell size |
| `L` | layer count, default `1` | number of vertical layers (floors) |
| `D_NORM` | `18.0` m | canonical distance normalizer for distance-like features |

`B` = batch size (number of parallel environments) is inferred from tensor shape 0.

## Fields and shapes

All floating tensors share one dtype (`float32` **or** `float64`) and one device; masks are `bool`.

| field | shape | dtype | contents |
|---|---|---|---|
| `pair_features` | `(B,R,K,8)` | float | per (robot, candidate) — see below |
| `candidate_features` | `(B,K,6)` | float | per candidate — see below |
| `candidate_slot_mask` | `(B,K)` | bool | candidate slot is a real candidate |
| `candidate_valid_mask` | `(B,R,K)` | bool | robot may select candidate |
| `map_features` | `(B,4*L,H,W)` | float | per layer: `[free, unknown, occupied, robots]` |
| `scalars` | `(B,R,4)` | float | `known_frac, frac_time, total_dist_norm, cur_layer_norm` |
| `robot_type` | `(B,R,2)` | float | one-hot robot type |
| `scan` | `(B,R,16)` | float | sector min-range / lidar_range |

### `pair_features` `(B,R,K,8)` — per (robot r, candidate k)

| idx | name | domain | definition |
|---|---|---|---|
| 0 | `rel_x` | `[-1,1]`-ish | `(cand_x - robot_x) / D_NORM` |
| 1 | `rel_y` | `[-1,1]`-ish | `(cand_y - robot_y) / D_NORM` |
| 2 | `path_cost` | `[0,1]`-ish | reachable path length `/ D_NORM` |
| 3 | `reachable` | `{0,1}` | 1 if a path exists from robot r to candidate k |
| 4 | `bearing_cos` | `[-1,1]` | cosine of bearing to candidate |
| 5 | `bearing_sin` | `[-1,1]` | sine of bearing to candidate |
| 6 | `same_layer` | `{0,1}` | 1 if robot and candidate are on the same layer |
| 7 | `layer_transitions` | `[0,1]` | number of stair/portal transitions on the path `/ 2` |

### `candidate_features` `(B,K,6)` — per candidate k (robot-independent)

| idx | name | domain | definition |
|---|---|---|---|
| 0 | `info_gain_norm` | `[0,1]` | expected information gain, normalized |
| 1 | `real_candidate` | `{0,1}` | 1 if this slot holds a real candidate (== `candidate_slot_mask`) |
| 2 | `nearest_robot_dist` | `[0,1]` | distance to nearest robot `/ D_NORM` |
| 3 | `openness` | `[0,1]` | local free-space openness |
| 4 | `layer_idx` | `[0,1]` | candidate layer index `/ max(L-1, 1)` |
| 5 | `is_stair_portal` | `{0,1}` | 1 if this candidate is a stair/portal transition point |

### `scalars` `(B,R,4)` — per robot (all in `[0,1]`)

`[0] known_frac`, `[1] frac_time` (elapsed fraction of the round budget),
`[2] total_dist_norm` (cumulative distance / budget), `[3] cur_layer_norm` (current layer `/
max(L-1,1)`).

## Invariants (enforced by `validate_decision3d_snapshot(snap, *, layers)`)

1. **Types.** Every field is a `torch.Tensor`.
2. **Device.** All tensors on the same device.
3. **Dtype.** All floating fields share one dtype ∈ {`float32`, `float64`}; both masks are `bool`.
4. **Shape.** Each field matches the exact shape above for the inferred `B`, the constants
   `R,K,H,W`, and the supplied `layers` (so `map_features` has `4*layers` channels).
5. **Finite.** Every floating field is all-finite (no NaN/Inf).
6. **Subset.** `candidate_valid_mask ⊆ candidate_slot_mask[:, None, :]` — a robot may only select a
   real candidate slot. (`valid & ~slot[:,None,:]` must be all False.)
7. **Domain.** Binary fields are exactly `{0,1}`; `[0,1]` and `[-1,1]` fields lie in range;
   `robot_type` is exact one-hot (last-dim sum == 1); `candidate_slot_mask == (real_candidate==1)`.
8. **Feasibility.** Every `(b,r)` decision is always feasible because action `K` (IDLE) is always
   available (see C2). The validator therefore does **not** require
   `candidate_valid_mask.any(-1)`; an all-invalid row is legal and resolves to IDLE.

## Relationship to the vendor `CandidateDecisionSnapshot` (index-for-index)

The front indices map **1:1** in meaning; C1 appends 3D-only layer features. (Vendor source:
`isaac_marl/isaac_marl/integrations/rrt_marl_vendor/observation_snapshot.py`.)

| C1 field | vendor field | correspondence |
|---|---|---|
| `pair_features[...,0:6]` | `pair_features (B,R,K,6)` | `rel_x, rel_y, path_cost, reachable, bearing_cos, bearing_sin` — same order |
| `pair_features[...,6:8]` | — | `same_layer, layer_transitions/2` (3D-only) |
| `candidate_features[...,0:4]` | `candidate_features (B,K,4)` | `info_gain, real_candidate, nearest_robot_dist, openness` — same order |
| `candidate_features[...,4:6]` | — | `layer_idx, is_stair_portal` (3D-only) |
| `candidate_slot_mask` | `candidate_slot_mask` | identical semantics (`real_candidate==1`) |
| `candidate_valid_mask` | `candidate_valid_mask` | identical semantics; subset of slot mask |
| `map_features` (L=1) | `map_features (B,4,128,128)` | `free, unknown, occupied, robots` — identical for L=1 |
| `scalars[...,0:3]` | `scalars (B,R,3)` | first 3 correspond; C1 adds `[3] cur_layer_norm` |
| `robot_type`, `scan` | `robot_type (B,R,2)`, `scan (B,R,16)` | identical |

**Normalization note.** The vendor pre-normalizes `path_cost`/distances into `[0,1]`; C1 defines an
explicit `D_NORM = 18.0` m so the 3D feature scale is stated in the contract. The **index
semantics** correspond 1:1; the numeric normalization is defined independently by C1.
