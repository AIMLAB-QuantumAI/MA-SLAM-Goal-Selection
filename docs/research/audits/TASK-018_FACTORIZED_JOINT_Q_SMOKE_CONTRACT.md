# TASK-018 Factorized Joint-Q Smoke Contract

## Scientific purpose

TASK-018 is a bounded systems and learning-dynamics qualification of the protected TASK-017
factorized matching-constrained joint-Q learner against real transitions from the immutable vendor
environment. A `PASS` establishes a valid collection, replay, finite-update, target-sync, checkpoint,
fresh-load, and model-selection-validation inference path. It is not evidence of convergence,
policy improvement, sample efficiency, generalization, or superiority over a baseline.

## Outcome-blind subset and schedule

The only scenario source is `POHANG-SPAWN-TRAIN-VAL-V2`. Within each split and stratum, scenarios
are sorted by `scenario_id` before outcomes are observed. Training binds the first two compact,
medium, and dispersed scenarios as `TC0/TC1`, `TM0/TM1`, and `TD0/TD1`. Validation binds the first
compact, medium, and dispersed scenarios as `VC0`, `VM0`, and `VD0`.

Training executes exactly three cycles of `TC0, TM0, TD0, TC1, TM1, TD1`, for 18 episodes. Each
episode collects at most 12 decisions and stops immediately on `terminated | truncated`. A
collector horizon does not fabricate an environment done flag. Three fresh-process validation
episodes execute `VC0, VM0, VD0`, at epsilon zero and with zero optimizer steps.

TASK-014 held-out scenarios and EXP-003 outcomes are prohibited for training, replay, model
selection, validation, checkpoint selection, or performance reporting.

## Replay semantics

Replay is a project-owned CPU FIFO with capacity 256. It stores storage-isolated, detached
`CandidateDecisionSnapshot` state and next state, per-robot reward, true terminated/truncated flags,
and the executed `(K+R)` matching columns. It never substitutes collapsed external actions for the
matching columns and never persists observation tensors. Sampling is uniform, without replacement
inside each batch, from a dedicated CPU generator. Only the sampled batch of 16 is transferred to
`cuda:0` and revalidated through the protected TASK-017 transition builder.

## Optimizer and Bellman objective

The single optimizer is `torch.optim.Adam(lr=1e-4, betas=(0.9,0.999), eps=1e-8,
weight_decay=0)`. Warm-up is 16 transitions. At most one update follows each newly collected
transition, for exactly 48 updates. The protected TASK-017 standard target-network maximum,
gamma 0.99, summed team reward, one-step target, and mean squared TD error remain unchanged.
Double DQN, n-step returns, clipping or normalization of reward/targets, prioritized replay, Huber
loss, mixed precision, and checkpoint selection are absent. Every existing gradient must be finite;
global gradient norm is clipped to 10.0 before one optimizer step.

## Exploration and target schedule

Joint epsilon exploration uses the protected exact-matching selector, never independent robot
actions. For zero-based transition `t`, epsilon is
`1 + min(t / 63, 1) * (0.2 - 1)` and remains 0.2 from transition 63 onward.

The frozen target is created once before collection. Protected hard copies occur only after updates
8, 16, 24, 32, 40, and 48. The initial copy is not a scheduled sync. The target remains evaluation
mode and gradient-disabled. The final online and target states must be byte-equivalent at the state
tensor level because update 48 is a sync point.

## Checkpoint and validation inference

Exactly one atomic final checkpoint uses schema `factorized-joint-q-smoke-checkpoint-v1`. It stores
model, target, optimizer, frozen configs and provenance, counts, replay metadata (not contents), seed
roles, state fingerprints, and a deterministic synthetic probe description. A fresh Python process
strictly reconstructs and loads all three states, reproduces the probe, and then runs the three
predeclared validation inference episodes without an optimizer step or parameter mutation.

Training and validation must use isolated project-owned sandboxes, remove them after every session,
leave no `marl_explore` module loaded, and verify all 207 vendor files after every real episode.

## Status interpretation

- `PASS`: all preconditions, at least 64 real transitions, exactly 48 finite updates, six scheduled
  syncs, checkpoint round-trip, three valid validation episodes, cleanup, artifacts, and vendor
  integrity pass.
- `PARTIAL`: implementation/tests and at least one real transition pass, but a precisely documented
  runtime limitation prevents 48 updates, checkpoint round-trip, or validation inference while
  vendor integrity remains exact.
- `FAILED`: invalid execution, non-finite applied update, vendor mutation, fabricated/overwritten
  evidence, held-out use, prohibited scientific work, or material cleanup failure occurs.

## Carried limitations

The TASK-017 Q function is an additive unary factorization. Exact matching enforces exclusivity but
does not introduce pairwise selected-action interactions. The standard target-network maximum can
overestimate value; Double DQN remains a future ablation. This smoke uses a small selected subset,
one fixed map, no held-out evaluation, no full training, and no statistical or baseline comparison.
