# Project Scope

## Research objective

Develop cooperative multi-robot active exploration under ideal SLAM. A project-owned policy produces
robot-candidate and robot-IDLE utilities, and an exact one-to-one maximum-weight matcher converts
them to the unchanged external environment action contract.

The research question is coordinated assignment and learning, not SLAM estimation. Merged occupancy
and robot poses are exact.

## Ownership architecture

- `environment/**`: immutable third-party upstream used as environment, assets, maps, and baseline
  or reference implementation. Project work must not be authored or emitted there.
- `isaac_marl/**`: project-owned runtime implementation, integration, entry points, and bounded
  diagnostics.
- `docs/research/**`: project-owned research governance, reports, experiments, and task logs.
- `docs/vendor/**`: project-owned provenance and integrity records for external material.
- `runs/active_exploration/**`: future project-owned training artifacts.
- `results/active_exploration/**`: future project-owned evaluation artifacts.

Direct external runtime access must be isolated behind a project-owned adapter. The adapter will own
external-root resolution, import isolation, observation/action translation, and redirection of every
mutable output. This separation is an intended future boundary, not an implementation created by
TASK-001.

## Target assignment architecture

For batch size `E`, robot count `R`, and candidate budget `K`:

1. The unchanged external provider supplies shared candidates, features, and feasibility.
2. Project-owned scoring produces `U_candidate: (E,R,K)` and `U_idle: (E,R)`.
3. A project-owned feasibility builder forms `W: (E,R,K+R)`.
4. Columns `0..K-1` are shared, exclusive real candidates.
5. Columns `K..K+R-1` are private IDLE choices; only robot `i` may use `K+i`.
6. Exact one-to-one maximum-weight matching chooses one feasible column per robot.
7. Real column `j` decodes to external action `j`; every private IDLE column decodes to action `K`.
8. The external environment continues to receive an integer tensor shaped `(E,R)`.

## Phase A boundaries

Phase A may add a project-owned utility and matching path under `isaac_marl/**`, but it must preserve
the external candidate provider, reward, sensing, planning, map behavior, follower, collision, reset,
termination, and integer `(E,R)` step contract. The sequential/autoregressive external method remains
a baseline. RRT candidate replacement is a later isolated phase.

No Phase A convenience change may edit external source. External maps and assets remain read-only
inputs. Python bytecode, caches, checkpoints, runs, plots, diagnostics, and evaluation outputs must be
redirected outside `environment/**`.

## In scope

- Read-only audit of the external interface and filesystem side effects.
- A project-owned external adapter contract and later adapter implementation.
- Project-owned utility, feasibility, exact assignment, and action-decoding components.
- Independent assignment oracles and bounded tests.
- A separately decided learning objective after joint-action semantics are audited.
- Comparisons against the preserved sequential/autoregressive baseline.

## Out of scope

- Authorship or modification of third-party environment source, configuration, assets, maps, or
  generated files.
- SLAM uncertainty, covariance, loop closure, map-merging error, or tracking failure.
- Changes to external candidate generation, reward, sensing, planning, map, follower, collision,
  reset, or termination in Phase A.
- RRT replacement in Phase A.
- Treating a greedy selector as exact matching.
- Assuming categorical MAPPO/PPO reuse before joint distribution and optimization semantics are
  established.
- Combining multiple independent research changes in one task.

## Success conditions

- Ownership boundaries and external immutability are enforced.
- Shared candidate exclusivity, private IDLE feasibility, and decode contracts are satisfied.
- Matching is exact against an independent oracle and order-independent under defined permutations.
- External behavior and the sequential/autoregressive baseline remain unchanged.
- Mutable outputs cannot resolve under `environment/**`.
- The learning objective is justified rather than assumed.
- Every task contains one independently testable change and a persistent indexed task log.

