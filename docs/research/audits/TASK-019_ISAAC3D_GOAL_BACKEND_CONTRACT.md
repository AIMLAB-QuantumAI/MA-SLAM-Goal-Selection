# TASK-019 Isaac 3D Physical Goal Backend Contract

Status: frozen implementation contract for the bounded EXP-005 qualification.

## Execution boundary

The learning execution target after TASK-018 is one real Isaac Lab scene backed by Isaac Sim and
PhysX. The collision-oriented immutable vendor world is referenced directly at
`environment/rrt_marl/usd/tesla_world.usd`; three LoCoBot and one Stretch USD articulation are
referenced read-only. No module in `integrations/isaac3d_goal/` imports or executes the vendor
`marl_explore` tensor environment.

TASK-018/EXP-004 remains immutable historical evidence for 2D replay, TD, optimizer, hard target
synchronization, and checkpoint mechanics. Its checkpoint is not a 3D initialization.

## Frozen qualification configuration

| Field | Value |
|---|---|
| Environments | 1 |
| Robots / candidates | R=4 / K=32 |
| Robot order | LoCoBot, LoCoBot, LoCoBot, Stretch |
| Device | `cuda:0` |
| Physics / control | 1/60 s / decimation 4 |
| Scenario | V2 `TR000`, headings all zero |
| Decision cap | 2 |
| Option timeout | 8 s per decision |
| Occupancy | 0.1 m cells, origin (-13,-10), validated shape 180x260 |
| Snapshot map | 4x128x128 |

Every source and output path is an explicit absolute argument. Mutable output below
`environment/**` is rejected.

## Physical scene and sensing

The runtime creates the namespace `/World/Task019`, composes the collision world, and instantiates
four `Articulation` objects at the ordered V2 TR000 spawns. Runtime joint lookup must reproduce the
audited wheel names and commands always provide the two explicit runtime joint IDs. Root poses are
set only through the articulation initial state before reset; navigation never writes a root pose.

Each robot has one `MultiMeshRayCaster` on its audited LiDAR/root Xform and one base contact sensor.
The persisted physics trace records root pose and twist, wheel targets and measured velocities,
explicit joint IDs, contact force/state, LiDAR frame identity and beam/hit counts, goal distance, and
navigation status.

## Occupancy and candidates

Finite RayCaster hit XYZ positions are projected to XY: cells before the endpoint become free and
the endpoint becomes occupied. A non-finite no-hit return is extended along its beam direction to
the configured maximum range and all traversed cells become free. Frame tokens are strictly
increasing, preventing observation and centralized-state reads from integrating the same frame
twice. Coverage is reachable-free cells divided by the validated 22,268-cell component.

Frontiers are current free cells adjacent to unknown cells. Deterministic clustering and ranking
produce at most 32 shared slots, padded with exact zeros. Robot-specific BFS over current known-free
space produces reachability, geodesic cost, and retained paths. The resulting frozen
`CandidateDecisionSnapshot` contains exactly:

- `pair_features (1,4,32,6)`;
- `candidate_features (1,32,4)`;
- `candidate_slot_mask (1,32)`;
- `candidate_valid_mask (1,4,32)`;
- `map_features (1,4,128,128)`;
- `scalars (1,4,3)`;
- `robot_type (1,4,2)`;
- `scan (1,4,16)`.

No committed-goal history, robot index, candidate index, or selected-action history is added.

## Assignment and physical option

TASK-017 produces candidate and IDLE Q values for compatibility only. TASK-005 assembles the exact
`(1,4,36)` matching matrix, and TASK-004 solves it with shared real-candidate exclusivity and private
IDLE columns. The physical qualification executes the protected canonical heuristic
`3 * information_gain - path_cost`, not the untrained Q action.

For every non-IDLE assignment, the deterministic follower retains a current-grid path, chooses a
bounded lookahead point, computes heading error and `[v,w]`, clamps canonical per-type speed limits,
converts to differential-drive wheel angular velocities, and commands explicit joint IDs before
stepping PhysX. IDLE commands both wheels to zero. Arrival, invalid path, contact safety stop, and
timeout are terminal per-robot states; the option ends when all robots are terminal.

## Evidence and exclusions

EXP-005 must persist strict finite JSON/JSONL and finite numeric NPZ evidence, then generate five raw,
unsmoothed PNG diagnostics using the pure plotting tool. The pure verifier checks physical gates,
artifact schemas, source/figure hashes, and forbidden runtime counters.

TASK-019 creates no optimizer, calls no backward operation in its 3D runtime, performs no training,
loads or writes no checkpoint, runs no held-out evaluation, and never imports the vendor 2D runtime.
The single qualification is backend validity evidence only; it is not learned-performance evidence,
convergence evidence, or support for a policy comparison.
