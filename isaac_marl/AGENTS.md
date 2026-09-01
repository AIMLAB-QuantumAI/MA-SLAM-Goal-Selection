# AGENTS.md

Instructions for project-owned work under `isaac_marl/**`. The repository root `AGENTS.md` also
applies.

## Project-owned implementation boundary

This subtree owns future active-exploration integration and implementation. Keep the intended
separation below without creating empty directories before a task needs them:

- external-environment adapter: `isaac_marl/isaac_marl/integrations/rrt_marl_vendor/`;
- project-owned assignment implementation: `isaac_marl/isaac_marl/goal_assignment/`;
- project-owned entry points: `isaac_marl/scripts/`;
- bounded diagnostics and tests: `isaac_marl/tools/` or `isaac_marl/tests/`.

Code outside the adapter must not import `marl_explore` directly. The adapter owns explicit external
root resolution, import isolation, observation/action translation, and redirection of every mutable
external output. External map and asset paths remain read-only source inputs.

Do not edit `environment/**` to make an interface easier to consume. Project caches, bytecode, runs,
checkpoints, plots, diagnostics, and evaluation outputs must resolve outside `environment/**`.

## External write-risk controls

Future runners that import or execute external code must use `python -B` when practical, set
`PYTHONDONTWRITEBYTECODE=1`, resolve the external root explicitly, redirect all mutable output paths,
and fail before execution when any output resolves under `environment/**`. Hash the external tree
before and after bounded diagnostics that touch it. These requirements are governance; do not bypass
them with a direct import.

## Frozen interface and assignment contract

- The external 2D adapter continues to receive integer actions shaped `(E,R)` only for historical
  compatibility; learning after TASK-018 must not use it as the execution backend.
- Utilities remain `U_candidate: (E,R,K)` and `U_idle: (E,R)`.
- The exact matrix remains `(E,R,K+R)`: the first `K` shared real candidates are exclusive; the last
  `R` columns are private IDLE choices, and robot `i` may use only `K+i`.
- Private IDLE choices decode to the external action `K`.
- Canonical future learning uses Isaac Lab / Isaac Sim / PhysX 3D physical execution with vendor
  USDs as immutable inputs. The direct user-authorized `TERRA-078_*` exception is an explicitly
  labelled ideal-BFS-path kinematic ablation that retains the Isaac scene/RayCaster but uses
  declared planar navigation pose writes and ignores collision dynamics. It is not physical-run
  evidence. The direct user-authorized `TERRA-085_*` successor retains the same labelled kinematic
  execution and adds a project-owned all-room coverage objective; it is not physical execution.
  TASK-018/EXP-004 remains historical 2D algorithmic evidence, and its checkpoint must
  not initialize the 3D model.
- Factorized Q remains a high-level matching-column goal selector and exact matching remains the
  joint assignment operator. Physical variants use the deterministic differential-drive
  controller; only `TERRA-078_*` and its `TERRA-085_*` all-room successor may use the D-055
  constant-speed ideal BFS-path execution contract.
  A 2D ground-plane occupancy belief projected from 3D RayCaster hits is permitted and is not a 2D
  dynamics simulator.
- External sequential/autoregressive code is a baseline, not the implementation target.
- A new matching path must be independent of robot decision order. RRT replacement remains a later
  isolated phase, and the learning objective remains open.

## Change discipline

Make one independently testable research change per task. Keep adapter, utility scoring, feasibility,
exact assignment, action decoding, learning integration, and diagnostics separable. Do not add a
solver, network, trainer, runner, or adapter in a documentation-only task.

Do not run training, evaluation, Isaac Sim, external imports, or rollouts unless explicitly
authorized. Every task must follow the primary-log and index requirements in root `AGENTS.md`; a
missing `docs/research/logs/` entry or `docs/research/TASK_LOG_INDEX.md` row makes it incomplete.
