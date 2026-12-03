# TASK-016A Candidate Availability Diagnosis

Verdict: `CONFIRMED_PER_ROBOT_REACHABILITY_STARVATION`

## Scope and protocol

This report compares two fresh-process CUDA reset-only captures for each of the seven TASK-016 failures. Each process constructed one environment, used the constructor's single reset, called project `get_obs()` once, and called external `step()` zero times. A failed candidate-availability contract was retained as evidence.

## Source-backed candidate-mask semantics

- Candidate refresh: `environment/rrt_marl/marl_explore/env.py:74-96`.
- Global frontier detection: `environment/rrt_marl/marl_explore/frontier.py:20-32`.
- Per-robot planner cost: `environment/rrt_marl/marl_explore/env.py:83-96` and `environment/rrt_marl/marl_explore/planner.py:83-138`.
- Action mask (`real & reach & not_banned`) and always-valid IDLE: `environment/rrt_marl/marl_explore/env.py:104-113`.
- Reset ban initialization and candidate refresh: `environment/rrt_marl/marl_explore/env.py:55-71`.
- Candidate mask returned by `get_obs()`: `environment/rrt_marl/marl_explore/env.py:376-427`.
- `K`, `MAX_GOAL_COST`, and frontier-cluster configuration: `environment/rrt_marl/marl_explore/config.py:70-80`.

The ground-truth reachable component is the map-level connected component cached by the vendor runtime. Initial belief-space path reachability is a per-robot, per-candidate planner result bounded by `MAX_GOAL_COST`. Global frontier detection creates the shared K-slot representation. Robot-specific action validity then combines `real & reach & not_banned`; IDLE is outside that real-candidate prefix.

## Per-scenario evidence

| Scenario | Slots | Valid per robot | Reachable per robot | Zero-valid robots | CPU hypothesis | Repeated |
|---|---:|---|---|---|---|---|
| TR102 | 32 | [0, 32, 28, 6] | [0, 32, 28, 6] | [0] | True | True |
| TR108 | 32 | [21, 0, 0, 32] | [21, 0, 0, 32] | [1, 2] | True | True |
| TR150 | 32 | [0, 32, 32, 11] | [0, 32, 32, 11] | [0] | False | True |
| TR196 | 32 | [30, 0, 31, 20] | [30, 0, 31, 20] | [1] | True | True |
| TR224 | 32 | [32, 2, 30, 0] | [32, 2, 30, 0] | [3] | False | True |
| VA048 | 32 | [7, 32, 0, 32] | [7, 32, 0, 32] | [2] | True | True |
| VA056 | 32 | [30, 0, 9, 25] | [30, 0, 9, 25] | [1] | True | True |

All seven a/b comparisons apply scenario, complete/field fingerprint, candidate count, candidate-table, reachable-cache, protocol, code-hash, and map-hash gates. The JSON companion contains every gate result and both capture summaries.

## Interpretation

The verdict distinguishes a shared-slot generation failure from robot-specific planner reachability starvation. It does not evaluate policy quality, rewards, training outcomes, or episode behavior. Candidate availability at reset is only a future split-eligibility gate.

## Frozen future repair

The v1 split remains immutable historical `PARTIAL` evidence. The separately persisted repair contract proposes `POHANG-SPAWN-TRAIN-VAL-V2`, replaces only the seven diagnosed IDs with training medium/dispersed and validation dispersed quotas of 3/2/2, preserves the other 293 scenarios, and forbids policy-outcome selection. TASK-016A creates no v2 split and selects no replacement.
