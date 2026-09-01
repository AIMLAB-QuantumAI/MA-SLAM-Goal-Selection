# TASK-002 External Environment Interface Audit

## Audit Status and Evidence Standard

- **OBSERVED** — Status is `PASS` for a static source audit. The pre-audit external snapshot verified
  all 207 files with zero missing, extra, duplicate, or mismatched entries; runtime behavior was not
  executed. Snapshot authority: `docs/vendor/environment_snapshot.sha256:1-207`.
- **OBSERVED** — Every source-declared behavior below is marked `OBSERVED` and cites executable source
  as `path:line-start-line-end`. Comments and transfer/design documents are secondary evidence.
- **INFERENCE** — Statements derived from Python control flow or package semantics, but not directly
  guaranteed by the external source, are marked `INFERENCE`.
- **UNVERIFIED** — Device-specific behavior, dependency compatibility, runtime tensor values, library
  side effects, and performance remain unverified because no repository runtime module was imported
  and no environment was constructed, reset, or stepped.
- **RECOMMENDATION** — Project-side design requirements are proposals pending implementation review;
  no adapter, solver, model, trainer, evaluator, or runner was created.

- **UNVERIFIED** — All tensor shapes in this report are source-declared, not runtime-verified.

## Source Inventory and Ownership

| Label | Inventory result |
|---|---|
| **OBSERVED** | `environment/**` is externally supplied and immutable; project implementation belongs in `isaac_marl/**`. Governance references: `AGENTS.md:6-39`, `isaac_marl/AGENTS.md:6-29`. |
| **OBSERVED** | Every requested governance, transfer, project, and external runtime file existed. The external static scan covered all 44 Python files under `environment/rrt_marl/`; the exact inventory and commands are in the TASK-002 raw transcript. |
| **OBSERVED** | The external transfer manifest names `marl_explore/`, its nine core modules, training/evaluation entry points, maps, launchers, and USD assets. Secondary evidence: `environment/MANIFEST.txt:3-55`. |
| **OBSERVED** | `marl_explore/__init__.py` is a zero-byte file. Importing only the package initializer therefore has no source-defined package action; importing a submodule executes that submodule and its dependencies. File-size evidence is recorded in the task transcript. |
| **OBSERVED** | No `pyproject.toml`, `setup.py`, `setup.cfg`, `requirements.txt`, `Pipfile`, or `environment.yml` exists at `environment/rrt_marl/`; the exact missing-path inventory is recorded in the task transcript. |

- **OBSERVED** — Files read in full included the required governance and vendor records, all requested
  project-owned package/entry-point files, all requested transfer/design documents, and the fourteen
  requested external runtime/training/evaluation files. Every external Python file was additionally
  parsed with `ast.parse` or searched statically for writes, imports, path mutation, subprocesses,
  and module-level calls. No source file was executed. The exhaustive inventory and commands are in
  the TASK-002 primary and raw logs.

## Import and Package Topology

1. **OBSERVED** — Legacy entry points import `marl_explore` as a top-level package, for example
   `from marl_explore ...`; they do not establish the package path themselves.
   `environment/rrt_marl/train_mappo.py:27-29`,
   `environment/rrt_marl/train_autoregressive.py:19-20`,
   `environment/rrt_marl/eval_policy.py:13-15`.
2. **INFERENCE** — Because the external root has no packaging metadata, `marl_explore` becomes
   importable when `environment/rrt_marl` is the script directory, current import root, or an explicit
   `PYTHONPATH`/`sys.path` entry. An editable installation is neither defined nor recommended.
3. **OBSERVED** — Importing `marl_explore.config` reads `MARL_BASE`, computes `_BASE`, constructs map,
   cache, and run paths, computes constants, and executes the reward-balance assertion at module
   import. `environment/rrt_marl/marl_explore/config.py:16-22`,
   `environment/rrt_marl/marl_explore/config.py:138-151`.
4. **OBSERVED** — Importing `marl_explore.env` imports NumPy, Torch, config, GridWorld, sensing,
   frontier, and planner; frontier creates `_NB4` as a module-level Torch tensor. No environment object
   is created until `ExploreMARLEnv(...)` is called.
   `environment/rrt_marl/marl_explore/env.py:13-24`,
   `environment/rrt_marl/marl_explore/frontier.py:10-17`.
5. **OBSERVED** — Importing project package `isaac_marl` imports `tasks`, then
   `active_slam_lowlevel`, imports Gymnasium and `agents`, and calls `gym.register`.
   `isaac_marl/isaac_marl/__init__.py:1-9`, `isaac_marl/isaac_marl/tasks/__init__.py:1-2`,
   `isaac_marl/isaac_marl/tasks/active_slam_lowlevel/__init__.py:1-19`.
6. **INFERENCE** — A normal import of
   `isaac_marl.integrations.rrt_marl_vendor` would execute the parent `isaac_marl/__init__.py` first,
   so the future adapter cannot currently be imported through its canonical package name without
   unrelated Gym task registration. The source does not launch Isaac Sim at registration time, but
   Gymnasium and task-registration dependencies are still coupled.
7. **OBSERVED** — Project train/play entry points prepend `isaac_marl/` to `sys.path`, import the
   package for registration, select the low-level Isaac task, and delegate with `runpy.run_path`.
   `isaac_marl/scripts/train.py:14-32`, `isaac_marl/scripts/play.py:7-25`.
8. **OBSERVED** — `isaac_marl.shared_spec` dynamically executes the separate
   `Deploy/marl/marl_explore/config.py` under an alias when that module is imported; it does not point
   to `environment/rrt_marl`.
   `isaac_marl/isaac_marl/shared_spec.py:12-35`.
9. **INFERENCE** — There is a top-level-name collision risk between the supplied package and other
   repository material named `marl_explore`; path order or a pre-existing `sys.modules` entry could
   select the wrong package. Persistent `sys.path` insertion also leaks resolution state to unrelated
   imports.
10. **RECOMMENDATION** — Use one controlled import-isolation strategy: accept an explicit vendor root,
    verify required files, reject a preloaded `marl_explore` whose `__file__` is outside that root,
    temporarily prepend only `environment/rrt_marl` under a process-wide lock, import inside the
    adapter factory, verify every loaded `marl_explore.*.__file__`, and restore `sys.path` immediately.
    Do not editable-install the vendor tree and do not expose vendor imports outside the adapter.

## Configuration and Path Binding

| Label | Binding | Source-declared behavior | Redirectability |
|---|---|---|---|
| **OBSERVED** | `_BASE` | `MARL_BASE` if set; otherwise two directories above `config.py`, i.e. the external `rrt_marl` root. `environment/rrt_marl/marl_explore/config.py:19-22` | Environment variable is read only when config is imported. |
| **OBSERVED** | map inputs | `EVAL_MAP_PGM = _BASE/map_pohang_open.pgm`; YAML likewise. `environment/rrt_marl/marl_explore/config.py:148-149` | Explicit public constructor arguments `map_pgm`, `map_yaml` exist. |
| **OBSERVED** | reachable cache | `CACHE_DIR = _BASE/.cache`. `environment/rrt_marl/marl_explore/config.py:150-150` | No `ExploreMARLEnv` constructor parameter. `GridWorld.compute_reachable(..., cache_dir=None)` accepts one, but the environment calls it without one. `environment/rrt_marl/marl_explore/env.py:33-34`, `environment/rrt_marl/marl_explore/gridworld.py:110-118`. |
| **OBSERVED** | training root | `RUNS_DIR = _BASE/runs`. `environment/rrt_marl/marl_explore/config.py:151-151` | Training config or project entry point must override it; the environment constructor has no run-root parameter. |
| **OBSERVED** | constructor defaults | `cell`, map paths, and spawns are config objects in the function signature. `environment/rrt_marl/marl_explore/env.py:25-27` | Explicit arguments are safe; default objects bind when `env.py` is executed. |
| **OBSERVED** | public path inputs | `cell`, `map_pgm`, `map_yaml`, `spawns`, `fixed_map`. `fixed_map` is stored but does not select another loading path in this class. `environment/rrt_marl/marl_explore/env.py:25-34` | Maps/spawns/cell can be explicit. Cache cannot. |
| **INFERENCE** | changing config attributes | Changing `C.CACHE_DIR` after config import but before construction should affect the runtime lookup in `compute_reachable`; changing `C.EVAL_MAP_PGM` after `env.py` defines the class would not change the already-bound constructor default. | This follows Python default-argument and module-attribute lookup semantics; it was not executed. |
| **UNVERIFIED** | cache redirection mechanism | External source does not make one mechanism unambiguous. A scoped config override, composition, or subclass/factory indirection could redirect cache without editing vendor source. | Select the mechanism only in an authorized implementation task with isolation tests. |

**RECOMMENDATION** — The adapter factory must require explicit external root, map paths, cache root,
run root, checkpoint root, result root, plot root, and temporary root. It must reject construction
until every mutable path is outside `environment/**`; it must not rely on `_BASE` defaults.

## External Environment Lifecycle

| API | Source-declared contract | Mutation and failure behavior | Filesystem effect |
|---|---|---|---|
| **OBSERVED** `ExploreMARLEnv(num_envs, device="cpu", cell=C.CELL, map_pgm=C.EVAL_MAP_PGM, map_yaml=C.EVAL_MAP_YAML, spawns=C.SPAWNS_WORLD, fixed_map=True)` | `num_envs` supplies `E`; `R=C.R`; map and tensors use the named device. The constructor loads the fixed PGM/YAML, computes reachability, allocates state, and calls `reset()`. `environment/rrt_marl/marl_explore/env.py:25-52` | Missing/unreadable map raises from `open`; non-P2 PGM hits an assertion. There is no explicit argument/type/range validation. `environment/rrt_marl/marl_explore/gridworld.py:22-54` | Cache read and, on miss, attempted cache directory/temp/final write. `environment/rrt_marl/marl_explore/gridworld.py:110-138` |
| **OBSERVED** `reset(env_ids=None)` | `None` becomes a device `arange(E)`; returns the observation dictionary. `environment/rrt_marl/marl_explore/env.py:55-71` | Resets selected beliefs, poses, headings, committed goals, counters, and bans; calls `reveal` for all environments, then refreshes all candidate caches. Partial reset therefore also recomputes shared batches. | No direct file API in reset; constructor cache work has already occurred. |
| **OBSERVED** `_refresh_candidates()` | Produces `_cents(E,K,2)`, `_cvalid(E,K)`, info/openness, robot-specific `_cost(E,R,K)`, reach cells, and distance fields. `environment/rrt_marl/marl_explore/env.py:74-96` | Replaces all candidate/planner caches from current belief and robot positions. | In-memory only in visible source. |
| **OBSERVED** `action_mask()` | Returns bool `(E,R,K+1)` on environment device; real slot is valid, reachable below `MAX_GOAL_COST`, and not banned; IDLE column is always true. `environment/rrt_marl/marl_explore/env.py:104-113` | Reads candidate/cost/ban state; no mutation. | None visible. |
| **OBSERVED** `apply_tentative(actions)` | Source expects `(E,R)` indices; it decodes without motion. `environment/rrt_marl/marl_explore/env.py:207-223` | Mutates `committed_goal` for all valid non-IDLE choices; candidates and masks are not refreshed. No explicit dtype/device/shape validation. | None visible. |
| **OBSERVED** `commit_one(r, action_r)` | Source expects robot index and `(E,)` action indices. `environment/rrt_marl/marl_explore/env.py:225-240` | Mutates only `committed_goal[:,r]`; later observations see the mutation. Candidate coordinates and action mask stay unchanged. | None visible. |
| **OBSERVED** `step(actions)` | Source declares long integer actions `(E,R)` in `[0,K]`; returns `(obs, reward(E,R), terminated(E), truncated(E), info)`. `environment/rrt_marl/marl_explore/env.py:242-243` | Commits goals, follows paths or teleports per config, updates poses/belief/scan/bans/time/count/reward/candidates, then auto-resets done environments. `environment/rrt_marl/marl_explore/env.py:244-334` | None visible after construction. |
| **OBSERVED** `get_obs()` | Returns exactly `cand`, `mask`, `global_map`, `scalars`, `robot_type`, `scan`. `environment/rrt_marl/marl_explore/env.py:376-427` | Computes tensors; no state mutation except temporary allocations. | None visible. |
| **OBSERVED** close/cleanup | `ExploreMARLEnv` defines no `close`. SKRL wrapper `render` and `close` return `None`. `environment/rrt_marl/marl_explore/env_skrl.py:120-124` | No cleanup contract exists for direct environment resources. | None visible. |

**OBSERVED** — Direct `step` does not validate shape, dtype, or device before Torch indexing. Values
greater than `K` are clamped to `K` for mask lookup, are not equal to IDLE, and are then clamped to
`K-1` for goal lookup; source control flow therefore converts them into a drive to candidate `K-1`
rather than rejecting them. Negative values are not lower-clamped before `gather`.
`environment/rrt_marl/marl_explore/env.py:245-256`.

**RECOMMENDATION** — The adapter must reject wrong shape, non-integer dtype, wrong device, negative
values, and values greater than `K` before vendor `step`; it must never rely on vendor clamping.

## Observation Schema

### Returned entries

| Key | Source-declared shape, dtype, device | Semantics and dependencies | Simultaneous-utility suitability | Evidence |
|---|---|---|---|---|
| `cand` | `(E,R,K,13)`, floating tensor on environment device | Robot-candidate pair features; indices 6, 7, 12 and goal-derived context depend on `committed_goal`. | **CONDITIONAL**: capture once before current-round commits; separate sequential features. Ideal belief/pose use is permitted by ideal-SLAM scope. | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:380-413` |
| `mask` | `(E,R,K+1)`, bool, environment device | Robot-specific reachability plus shared real validity/ban; final IDLE true. No committed-goal dependency. | **YES** as frozen feasibility snapshot for the matching matrix. | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:104-113`, `environment/rrt_marl/marl_explore/env.py:414-414` |
| `global_map` | `(E,5,128,128)`, float, environment device | Channels free, unknown, occupied, robot locations, committed goals; one tensor per environment, not per robot. | **CONDITIONAL**: map/robot channels are order-independent; goal channel must be frozen before current-round commits. It is a merged belief map, consistent with ideal SLAM. | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:416-417`, `environment/rrt_marl/marl_explore/env.py:429-459` |
| `scalars` | `(E,R,3)`, float, environment device | option fraction, valid-candidate fraction, normalized minimum cost; robot-specific through mask/cost. | **YES** from one snapshot. No coverage scalar is returned here. | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:418-424` |
| `robot_type` | `(E,R,2)`, float one-hot, environment device | Fixed robot type. | **YES**; robot-index/type dependent, not decision-order dependent. | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:35-36`, `environment/rrt_marl/marl_explore/env.py:425-427` |
| `scan` | `(E,R,16)`, float normalized to each robot's range, environment device | Per-robot sector minimum ranges from the latest ideal ray reveal. | **YES** from one snapshot; robot-dependent and ideal-sensing compatible. | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:349-362`, `environment/rrt_marl/marl_explore/env.py:415-415` |

### `cand` feature indices

| Index | Executable semantic/formula | Dependence | Order-independent use | Evidence |
|---|---|---|---|---|
| 0 | `(candidate_x - robot_x) / 16` | robot-candidate | safe from one snapshot | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:381-382`, `environment/rrt_marl/marl_explore/env.py:411-413` |
| 1 | `(candidate_y - robot_y) / 16` | robot-candidate | safe from one snapshot | **OBSERVED** same as above |
| 2 | `min(path_cost, MAX_GOAL_COST) / MAX_GOAL_COST` | robot-specific cost | safe; use mask to distinguish clipped invalid values | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:383-385` |
| 3 | unknown-cell information gain divided by `_info_norm`, clipped to 1 | shared candidate feature expanded over robots | safe and ideal-map compatible | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:80-82`, `environment/rrt_marl/marl_explore/env.py:386-386` |
| 4 | `path_cost < MAX_GOAL_COST` | robot-specific reachability | safe feasibility/pair feature | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:385-385` |
| 5 | `_cvalid` | shared candidate validity | safe; padding indicator | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:387-387` |
| 6 | another robot has a committed goal within `CLAIM_RADIUS` | robot-specific, committed-goal state | freeze from pre-decision state or recompute without current-round commit order | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:388-397` |
| 7 | candidate is near this robot's committed goal | robot-specific hysteresis/history | freeze from pre-decision state; do not update row-by-row | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:389-393` |
| 8 | minimum candidate-to-any-robot distance divided by 16, clipped to 1 | candidate/team-position feature, expanded over robots | safe from one snapshot | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:398-400` |
| 9 | cosine of robot-relative bearing | robot-candidate | safe | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:409-413` |
| 10 | sine of robot-relative bearing | robot-candidate | safe | **OBSERVED** same as above |
| 11 | free-density openness around candidate | shared candidate feature | safe | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:82-82`, `environment/rrt_marl/marl_explore/env.py:410-413` |
| 12 | distance to nearest other committed goal divided by `COMMIT_NORM`, clipped to 1 | robot-specific, committed-goal state | freeze/recompute from the pre-decision team state; never sequentially refresh | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:401-408` |

**OBSERVED** — Design documentation says `F=12` with a different feature order, while executable
source and model code use 13 features. Documentation: `environment/rrt_marl/MARL_DESIGN.md:124-138`;
executable authority: `environment/rrt_marl/marl_explore/env.py:380-413`,
`environment/rrt_marl/marl_explore/models.py:21-21`.

**OBSERVED** — `ExploreMARLEnvSKRL` flattens actor observations in the order
`cand(32*13) | scalars(3) | scan(16) | robot_type(2) | mask(33)`, source-declared total 470, and
does not include `global_map` in the actor vector.
`environment/rrt_marl/marl_explore/env_skrl.py:49-58`,
`environment/rrt_marl/marl_explore/models.py:47-56`.

## Candidate Identity and Matching Compatibility

1. **OBSERVED** — Candidate coordinates are generated once per environment by `Fr.detect` and stored
   canonically in `self._cents(E,K,2)`; the same tensor is repeated over robots only for robot-specific
   cost lookup. Thus slot `j` denotes the same world coordinate for every robot within one candidate
   snapshot. `environment/rrt_marl/marl_explore/env.py:74-94`.
2. **OBSERVED** — Candidates come from the shared merged belief frontier, not from a per-robot
   detector. `environment/rrt_marl/marl_explore/frontier.py:20-32`.
3. **OBSERVED** — Ordering is descending coarse-cell frontier count through `topk`; unused slots are
   zero-filled and marked invalid. `environment/rrt_marl/marl_explore/connected.py:59-93`.
4. **UNVERIFIED** — Tie ordering from backend `topk` is not specified by this source. Stable ordering
   across devices or tied values requires runtime evidence.
5. **OBSERVED** — Candidates refresh on reset and after every external `step`; belief changes before
   the post-step refresh, so slot ordering and coordinates can change between option steps.
   `environment/rrt_marl/marl_explore/env.py:55-71`,
   `environment/rrt_marl/marl_explore/env.py:276-327`.
6. **OBSERVED** — Shared validity is `_cvalid(E,K)`; action validity is represented by
   `mask(E,R,K+1)`. Reachability and cost are robot-specific, while information gain and openness are
   candidate-specific. `environment/rrt_marl/marl_explore/env.py:78-94`,
   `environment/rrt_marl/marl_explore/env.py:104-113`.
7. **OBSERVED** — `commit_one` and `apply_tentative` mutate committed goals but neither refresh
   candidates nor alter the mask. Subsequent observations change features 6, 7, 12 and the global-map
   goal channel. `environment/rrt_marl/marl_explore/env.py:207-240`,
   `environment/rrt_marl/marl_explore/env.py:388-413`,
   `environment/rrt_marl/marl_explore/env.py:449-459`.
8. **RECOMMENDATION** — A simultaneous utility path must obtain one observation/mask snapshot before
   any current-round `commit_one` or `apply_tentative`. Features 6, 7, 12 and the goal-map channel must
   either be frozen as previous-state history or recomputed symmetrically; they must not change while
   robot utility rows are produced.
9. **INFERENCE** — Candidate column exclusivity is semantically meaningful within that frozen
   snapshot because all rows address the same `_cents[:,j]`; exclusivity is not enforced by the
   external mask and must be enforced by project-owned matching before `step`.

**INFERENCE** — Matching-compatibility verdict: `CONDITIONALLY MATCHING-COMPATIBLE`.

**RECOMMENDATION** — The conditions are: one refresh/snapshot per joint decision; no sequential goal
mutation during scoring; shared slots `0..K-1`; robot-specific feasibility from the frozen mask;
private IDLE columns only in project space; duplicate real candidates rejected before external step;
and all private IDLE choices decoded to external action `K`.

## Sequential Baseline Semantics

- **OBSERVED** — Training uses fixed robot order `0..R-1`; for each robot it repacks the observation,
  samples and records that robot's log probability, then calls `commit_one` before the next robot.
  `environment/rrt_marl/train_autoregressive.py:107-124`.
- **OBSERVED** — Each stored actor observation/log probability is conditioned on earlier robots'
  current-round committed goals but not later robots' current-round choices; the critic state is
  packed after all commits. `environment/rrt_marl/train_autoregressive.py:110-128`.
- **OBSERVED** — PPO recomputes categorical log probabilities from each stored conditional
  observation and action. `environment/rrt_marl/train_autoregressive.py:166-190`.
- **OBSERVED** — Autoregressive evaluation uses the same fixed order but deterministic argmax rather
  than sampling, committing after each robot. `environment/rrt_marl/eval_autoregressive.py:46-69`.
- **OBSERVED** — `eval_policy.py` instead obtains all agent actions from one wrapper observation and
  steps them together, so it is not the same conditional evaluation path.
  `environment/rrt_marl/eval_policy.py:45-59`.
- **INFERENCE** — The autoregressive baseline is not permutation invariant: robot index determines
  which policies see current-round commitments first, and no source permutes or symmetrizes that
  order. This is a structural consequence, not a criticism of sequential modeling.
- **RECOMMENDATION** — Preserve this code and its fixed-order semantics as the baseline. The new
  matching path must not call its commit loop while generating joint utilities.

## Reward, Termination, Truncation, and Auto-Reset

- **OBSERVED** — Reward is source-declared `(E,R)` and combines exclusive newly revealed reachable
  area, normalized travel cost, collision, idle, wasted-idle, invalid-selection, shared round-time,
  dispersion, and center terms. `environment/rrt_marl/marl_explore/env.py:284-320`.
- **OBSERVED** — `terminated(E)` is coverage at or above `COVER_THRESH`; `truncated(E)` is option-count
  or simulated-time limit. Both are per environment, not per agent.
  `environment/rrt_marl/marl_explore/env.py:321-325`.
- **OBSERVED** — `info` contains pre-reset `coverage(E)`, `delta_area(E)`, `dist(E,R)`,
  `collided(E,R)`, and `frontiers_exist(E)`. It is built before automatic reset.
  `environment/rrt_marl/marl_explore/env.py:323-334`.
- **OBSERVED** — Done environments are reset before the returned observation is generated. No
  terminal observation is saved in `info`; therefore the terminal observation is not accessible from
  the direct return contract. `environment/rrt_marl/marl_explore/env.py:330-334`.
- **RECOMMENDATION** — The adapter/trainer must capture termination flags and pre-reset metrics from
  `info` before associating the returned observation with the next episode.
- **OBSERVED** — The SKRL wrapper converts `term | trunc` into each agent's `terminated` tensor and
  returns all-zero `truncated`, losing the direct distinction.
  `environment/rrt_marl/marl_explore/env_skrl.py:99-118`.
- **OBSERVED** — This conflicts with the design document's stated truncation-bootstrap semantics.
  Documentation: `environment/rrt_marl/MARL_DESIGN.md:182-182`,
  `environment/rrt_marl/MARL_DESIGN.md:291-291`; executable authority:
  `environment/rrt_marl/marl_explore/env_skrl.py:103-112`.

## Filesystem Side-Effect Matrix

| Lifecycle stage | Label and visible risk | Default destination | Under `environment/**` by default? | Redirection / guard | Severity |
|---|---|---|---|---|---|
| source inspection | **RECOMMENDATION** — text/hash/AST reads only | none | No | Do not import; use project log paths | LOW |
| module import | **INFERENCE** — Python may emit `__pycache__/*.pyc`; source has no bytecode guard | beside imported modules | **Yes** for vendor imports | `python -B`, `PYTHONDONTWRITEBYTECODE=1`, pre/post snapshot | CRITICAL |
| module import | **OBSERVED** — config reads env and binds paths; no explicit file write. `environment/rrt_marl/marl_explore/config.py:16-22`, `environment/rrt_marl/marl_explore/config.py:148-151` | none | No explicit write | validate bound paths after isolated import | MEDIUM |
| environment construction | **OBSERVED** — reachable cache load; on miss `makedirs`, temp `torch.save`, `os.replace`; write exceptions are swallowed. `environment/rrt_marl/marl_explore/gridworld.py:110-138` | `_BASE/.cache/reach_<hash>.pt` plus PID temp | **Yes** | no env constructor argument; adapter guard and controlled redirection required before construction | CRITICAL |
| reset | **OBSERVED** — belief/reveal/candidate state only. `environment/rrt_marl/marl_explore/env.py:55-96` | none | No | preconstruction cache guard remains sufficient | LOW |
| observation generation | **OBSERVED** — tensor allocation/packing only. `environment/rrt_marl/marl_explore/env.py:376-459` | none | No | no output path | LOW |
| step | **OBSERVED** — in-memory motion, reveal, reward, candidate refresh, auto-reset. `environment/rrt_marl/marl_explore/env.py:242-334` | none | No | preserve snapshot checks around bounded future runs | LOW |
| candidate refresh | **OBSERVED** — Torch planner/frontier state only. `environment/rrt_marl/marl_explore/env.py:74-96` | none | No | none beyond process caches | LOW |
| planner initialization | **OBSERVED** — cost/distance tensors only. `environment/rrt_marl/marl_explore/planner.py:42-137` | none | No | none visible | LOW |
| training: legacy MAPPO | **OBSERVED** — SKRL experiment directory is `C.RUNS_DIR`, write/checkpoint intervals are configured. `environment/rrt_marl/train_mappo.py:76-94` | `_BASE/runs/<experiment>` | **Yes** | project trainer must supply guarded roots; do not use vendor entry point | CRITICAL |
| training: autoregressive | **OBSERVED** — creates checkpoint directory, TensorBoard writer, milestone and best checkpoints. `environment/rrt_marl/train_autoregressive.py:71-84` | `_BASE/runs/<exp>/...` | **Yes** | explicit project-owned run/checkpoint roots required | CRITICAL |
| evaluation: legacy policy/autoregressive | **OBSERVED** — no explicit result file, but construction triggers reachable-cache behavior. `environment/rrt_marl/eval_policy.py:45-59`, `environment/rrt_marl/eval_autoregressive.py:35-69` | `_BASE/.cache` on miss; stdout metrics | **Yes** for cache | project wrapper/factory required | HIGH |
| evaluation/diagnostics: newer scripts | **OBSERVED** — diagnostic/eval scripts default to repository-root `results/**`; several redirect `C.CACHE_DIR` under their run directory. `environment/rrt_marl/diagnose_reward_and_reset.py:914-1009`, `environment/rrt_marl/eval_diversity.py:945-1028`, `environment/rrt_marl/eval_visual_like.py:604-709`, `environment/rrt_marl/eval_visual_dagger.py:693-803`, `environment/rrt_marl/eval_visual_rl.py:728-845` | repository `results/**` | No by default | CLI overrides still need descendant-of-vendor rejection | MEDIUM |
| visualization | **OBSERVED** — evaluation/training/report scripts save PNGs under run/output directories. Representative sources: `environment/rrt_marl/build_kpi_evidence_tables.py:646-768`, `environment/rrt_marl/eval_diversity.py:737-771`, `environment/rrt_marl/train_visual_rl_finetune.py:670-735` | repository `results/**` by default | No by default | guarded plot root required | MEDIUM |
| checkpoint save | **OBSERVED** — visual BC/DAgger/RL scripts use `torch.save` beneath configurable repository-root result runs. `environment/rrt_marl/train_visual_bc.py:412-559`, `environment/rrt_marl/train_visual_dagger.py:884-1113`, `environment/rrt_marl/train_visual_rl_finetune.py:824-945` | repository `results/visual_like/**` | No by default | guarded checkpoint root; reject hostile override | HIGH |
| report/evidence builders | **OBSERVED** — JSON/CSV/Markdown/PNG/ZIP/temp/copies are written below configurable repository-root `results/**`. `environment/rrt_marl/build_kpi_acceptance_package.py:1161-1185`, `environment/rrt_marl/build_final_evidence_bundle.py:648-702`, `environment/rrt_marl/build_submission_archive.py:135-143`, `environment/rrt_marl/build_submission_archive.py:452-469` | repository `results/final_kpi/**` | No by default | project output guard required for overrides | MEDIUM |
| map/USD conversion | **OBSERVED** — explicit/current-working-directory outputs create PGM/YAML/PNG/USD/textures. `environment/rrt_marl/doors_open_map.py:23-23`, `environment/rrt_marl/doors_open_map.py:60-71`, `environment/rrt_marl/doors_open_map.py:166-205`, `environment/rrt_marl/dae_to_usd.py:86-174`, `environment/rrt_marl/sdf_to_usd_boxes.py:135-214`, `environment/rrt_marl/sdf_to_usd_world.py:278-378`, `environment/rrt_marl/urdf_to_usd_standalone.py:94-220` | caller path or current directory | Potentially **Yes** | never invoke through adapter; explicit outside-vendor path guard | HIGH |
| simulator/scene import | **OBSERVED** — `scene_loader.py` parses arguments, prechecks assets, and constructs `SimulationApp` at module level. `environment/rrt_marl/scene_loader.py:89-166` | library-controlled logs/caches, not declared | **UNVERIFIED** | never import as a library; simulator task needs separate isolation | CRITICAL |
| shutdown | **OBSERVED** — SKRL wrapper `close()` is a no-op. `environment/rrt_marl/marl_explore/env_skrl.py:120-124` | none | No | adapter close must define its own bookkeeping | LOW |

- **OBSERVED** — Static searches found no explicit download API or lock-file creation in the 44
  external Python files.
- **UNVERIFIED** — Torch, Gymnasium, Matplotlib, SKRL, and Isaac libraries may use user/global caches
  or logs not named in external source. Downloaded-asset and library lock behavior cannot be ruled out
  statically.
- **RECOMMENDATION** — Every future runner must validate all mutable roots, set a project temporary
  directory, and compare the external snapshot before and after any authorized import/execution.

## Project-Side Coupling

1. **OBSERVED** — No existing `isaac_marl/**` Python file imports the supplied
   `environment/rrt_marl/marl_explore` or resolves a path into `environment/**`; the only textual
   `marl_explore` coupling is `shared_spec.py` pointing at the separate `Deploy` config.
   `isaac_marl/isaac_marl/shared_spec.py:17-35`.
2. **OBSERVED** — Project package initialization registers the low-level Isaac Gym task as described
   in Import and Package Topology. `isaac_marl/isaac_marl/__init__.py:1-9`.
3. **INFERENCE** — The future adapter at the frozen conceptual location cannot currently be imported
   by normal package import without that registration side effect; this is a package-initialization
   coupling risk, not an Isaac simulator launch.
4. **OBSERVED** — Current train/play scripts are dedicated to
   `Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0` and delegate to Isaac Lab SKRL scripts.
   `isaac_marl/scripts/train.py:19-32`, `isaac_marl/scripts/play.py:12-25`.
5. **RECOMMENDATION** — The high-level external exploration environment should use a separate
   project-owned entry point. It should not share the current low-level Isaac train/play launcher or
   task-registration lifecycle.
6. **INFERENCE** — Importing the adapter from task-registration code would create a circular risk if
   the adapter later imported project task modules. The adapter contract must forbid imports from
   `isaac_marl.tasks` and keep vendor loading lazy inside its factory.

## Direct Environment vs. SKRL Wrapper

| Dimension | Direct `ExploreMARLEnv` | `ExploreMARLEnvSKRL` |
|---|---|---|
| Dependencies | **OBSERVED** NumPy, Torch and core modules. `environment/rrt_marl/marl_explore/env.py:13-20` | **OBSERVED** Adds Gymnasium, NumPy, wrapper models and Torch functional APIs. `environment/rrt_marl/marl_explore/env_skrl.py:9-15` |
| Observation | **OBSERVED** Structured six-key tensor dict. `environment/rrt_marl/marl_explore/env.py:426-427` | **OBSERVED** Fixed agent-name dict with flattened 470-d actor vectors and custom shared state. `environment/rrt_marl/marl_explore/env_skrl.py:49-78` |
| Action | **OBSERVED** Integer tensor `(E,R)`. `environment/rrt_marl/marl_explore/env.py:242-243` | **OBSERVED** Fixed-name dict is reshaped, cast to long, stacked in `AGENTS` order, and moved to the vendor device. `environment/rrt_marl/marl_explore/env_skrl.py:98-102` |
| State/private coupling | **OBSERVED** Core public obs/action lifecycle; canonical coordinates remain private. | **OBSERVED** Reads `_global_map`, `gw`, `pos`, `type_onehot`, `_cents`, `_cost`, `_csize`, `_cvalid` and maintains `_state`. `environment/rrt_marl/marl_explore/env_skrl.py:59-77` |
| Done semantics | **OBSERVED** Preserves separate `terminated` and `truncated`. | **OBSERVED** Folds both into terminated and zeros truncation. `environment/rrt_marl/marl_explore/env_skrl.py:103-118` |
| Info | **OBSERVED** coverage, delta area, distance, collision, frontier presence. | **OBSERVED** Drops delta/distance/frontier fields and creates averaged episode fields. `environment/rrt_marl/marl_explore/env_skrl.py:112-118` |
| Matching fit | **INFERENCE** Direct tensor contract matches the frozen external `(E,R)` decode and leaves project policy/trainer design open. | **INFERENCE** Wrapper's categorical, agent-name, flattened-observation, fixed-order and altered-done assumptions couple the project to the old trainer contract. |
| Testing | **INFERENCE** Smaller surface: adapter can validate one tensor dict and one action tensor. | **INFERENCE** Requires SKRL/Gym spaces, private state packing, fixed agent names and done translation. |

**RECOMMENDATION** — Integration target: `BUILD A PROJECT-OWNED WRAPPER AROUND DIRECT ENVIRONMENT`.

**RECOMMENDATION** — Consume `marl_explore.env.ExploreMARLEnv` only inside the project adapter.
Do not use `ExploreMARLEnvSKRL` as the project integration boundary; it may remain vendor baseline
material.

## Adapter Contract v0

1. **RECOMMENDATION — Ownership.** The adapter is project-authored under the intended conceptual path
   `isaac_marl/isaac_marl/integrations/rrt_marl_vendor/`; vendor files remain unchanged and are never
   copied into project code.
2. **RECOMMENDATION — Vendor root.** Construction requires an explicit repository-relative or
   user-supplied `vendor_root`; resolve it strictly, require `marl_explore/env.py`,
   `marl_explore/config.py`, the selected PGM/YAML, and required assets, and reject symlink/relative
   ambiguity before import.
3. **RECOMMENDATION — Import isolation.** Only adapter implementation may import `marl_explore`; use
   the temporary-path/origin-validation strategy in section 3, no editable install, no persistent
   `sys.path` change, and no eager vendor import at adapter module import time.
4. **RECOMMENDATION — Mutable roots.** Factory input must explicitly include project-owned
   `cache_root`, `run_root`, `checkpoint_root`, `result_root`, `plot_root`, and `temp_root`; none may
   default from vendor config.
5. **RECOMMENDATION — Path guard.** Resolve every mutable destination with strict absolute semantics;
   reject equality with or descent from resolved `environment/`; reject missing-parent ambiguity and
   report the exact rejected path before vendor construction.
6. **RECOMMENDATION — Bytecode.** Launchers use `python -B` when practical and set
   `PYTHONDONTWRITEBYTECODE=1`; the adapter records the external pre-import snapshot result and checks
   for new/changed external files after every bounded authorized use.
7. **RECOMMENDATION — Factory.** Require explicit `num_envs`, device, vendor root, map PGM/YAML,
   spawns if overridden, cell if overridden, and all mutable roots. Validate `num_envs > 0`, device
   syntax, input-file containment/readability, and output isolation. TASK-003 must implement only
   skeleton/path validation and must not construct the vendor environment.
8. **RECOMMENDATION — Observation.** Accept exactly `cand`, `mask`, `global_map`, `scalars`,
   `robot_type`, `scan`; validate the source-declared shapes/dtypes/devices in section 6. Preserve a
   single decision snapshot. Expose stable pair features separately from sequential/history features
   6, 7, 12 and the goal-map channel.
9. **RECOMMENDATION — External action.** Before vendor step, require an integer tensor on a declared
   adapter device with exact shape `(E,R)` and values in `[0,K]`; convert to the vendor device only
   after validation. `K` is IDLE.
10. **RECOMMENDATION — Matching decode.** Solver output is project columns shaped `(E,R)`; real
    columns `<K` map directly; only robot `i` may receive private column `K+i`; that column maps to
    external `K`; any other private IDLE column is invalid; duplicate real columns are rejected before
    external step.
11. **RECOMMENDATION — Lifecycle.** `construct` (later authorized) → `reset` → capture/validate one
    `observe` snapshot → utility/matching outside adapter → `decode` → validate → `step` → preserve
    pre-reset info/flags → associate returned reset observation with next episode → `close` adapter
    bookkeeping. Never call `commit_one`/`apply_tentative` on the simultaneous path.
12. **RECOMMENDATION — Errors.** Define fail-closed project exceptions for invalid shape, dtype,
    device, action range, invalid/padded candidate, duplicate real candidate, illegal private IDLE,
    missing vendor/map/asset path, external integrity mismatch, mutable path under vendor root,
    detected vendor write, module-origin mismatch, and unsupported private-field drift.
13. **RECOMMENDATION — Private API policy.** Core operation uses public `reset`, `get_obs`,
    `action_mask`, and `step`. Do not reproduce SKRL wrapper private reads. Private-attribute policy:

    | Attribute | Classification | Policy |
    |---|---|---|
    | `_cents` | avoidable for slot-based matching; unavoidable only for explicit world-coordinate identity diagnostics | optional read-only diagnostic behind version checks; never mutate |
    | `_cvalid` | avoidable | derive from `cand[...,5]` and `mask` |
    | `_cost` | avoidable | use feature 2 plus mask; do not depend on raw private cost |
    | `_global_map` | avoidable | use public `get_obs()["global_map"]` |
    | `gw`, `pos`, `type_onehot`, `_csize`, `_state`, `_shared` | avoidable | SKRL-wrapper coupling; forbidden in v0 core |
    | `C.CACHE_DIR` module attribute | currently unavoidable redirection concern, but not a private attribute | construction remains disabled until an approved scoped mechanism is selected and tested |

    On vendor snapshot or symbol/schema drift, fail before construction and require a new audit; do
    not silently fall back to private fields.
14. **RECOMMENDATION — Integrity.** Verify `docs/vendor/environment_snapshot.sha256` before the first
    vendor import in a process and after every bounded diagnostic/run. Missing, extra, duplicate, or
    mismatched vendor files are blocking. Record counts, bytes, mismatches, command, and timestamp in
    project task/run evidence outside `environment/**`.
15. **RECOMMENDATION — Non-goals.** v0 contains no utility model, matching solver, reward change,
    candidate replacement, RRT, trainer/evaluator, or learning-objective decision.

## Risk Register

| Risk | Label | Severity | Required control |
|---|---|---|---|
| Vendor `.cache` write during construction | **OBSERVED** `environment/rrt_marl/marl_explore/gridworld.py:110-138` | CRITICAL | explicit guarded cache root before construction; integrity pre/post |
| Vendor bytecode | **INFERENCE** standard Python import behavior | CRITICAL | `-B`, `PYTHONDONTWRITEBYTECODE=1`, snapshot comparison |
| Wrong `marl_explore` selected | **INFERENCE** multiple same-name roots/path ordering | HIGH | temporary path, module-origin validation, reject preloaded collision |
| SKRL wrapper loses truncation and metrics | **OBSERVED** `environment/rrt_marl/marl_explore/env_skrl.py:99-118` | HIGH | wrap direct environment |
| Invalid `>K` action becomes candidate `K-1` | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:245-256` | HIGH | project-side exact range validation |
| Sequential features leak robot decision order | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:207-240`, `environment/rrt_marl/marl_explore/env.py:388-413` | HIGH | one pre-commit snapshot; freeze/recompute features |
| Candidate slots reorder after refresh | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:326-334`, `environment/rrt_marl/marl_explore/connected.py:81-93` | MEDIUM | assignments valid for one snapshot only; no cross-step slot identity |
| Project adapter import triggers Gym registration | **OBSERVED** `isaac_marl/isaac_marl/__init__.py:1-9` | MEDIUM | lazy adapter vendor load; separate follow-up if import-safe package init is required |
| Terminal observation unavailable | **OBSERVED** `environment/rrt_marl/marl_explore/env.py:328-334` | MEDIUM | capture pre-reset metrics; do not expect terminal obs |
| Vendor/source version drift | **UNVERIFIED** no external version API | HIGH | snapshot and schema/symbol checks; fail closed |

## Unverified Runtime Facts

- **UNVERIFIED** — No source-declared tensor shape, dtype, device placement, numerical range, or
  exception path was runtime-verified.
- **UNVERIFIED** — Actual dependency compatibility for Torch, Gymnasium, SKRL, NumPy, CUDA, and the
  external map parser was not tested.
- **UNVERIFIED** — Cache-hit/miss behavior, write permission behavior, atomic-replace behavior, and
  corrupted-cache recovery were not executed.
- **UNVERIFIED** — `topk` ordering for tied frontier counts across devices/backends is unknown.
- **UNVERIFIED** — Library-managed caches, log files, temporary files, lock files, or downloaded
  assets are not fully discoverable from the external Python source.
- **UNVERIFIED** — The package-registration comments claim Isaac-free registration, but no import was
  run to validate dependency availability or side effects.
- **UNVERIFIED** — Runtime feasibility of a scoped `C.CACHE_DIR` override and concurrency safety of
  temporary import-path isolation require a separately authorized diagnostic after guards exist.
- **OBSERVED** — Static `ast.parse` succeeded for all 44 external Python files; this proves only syntax
  parseability, not executable correctness. Exact AST command evidence is in the TASK-002 transcript.

## Recommended Next Single Change

**RECOMMENDATION** — `TASK-003: Implement a project-owned vendor adapter skeleton with explicit path
resolution and output guards, without constructing or stepping the external environment.`

**RECOMMENDATION** — The task must not import vendor or project runtime packages, must not create the
external environment, and must not add matching, utility, training, or evaluation behavior.
