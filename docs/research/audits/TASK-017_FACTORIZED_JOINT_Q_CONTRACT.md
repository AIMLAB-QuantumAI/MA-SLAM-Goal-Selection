# TASK-017 Factorized Matching-Constrained Joint-Q Contract

Status: **PASS**  
Classification: project-owned implementation and synthetic correctness evidence; not an experiment.

## Boundary and inputs

The implementation consumes only a validated TASK-006 `CandidateDecisionSnapshot`. It neither
imports nor executes the third-party environment. Its eight tensor fields retain the frozen
pair `(B,R,K,6)`, shared-candidate `(B,K,4)`, candidate masks, four-channel map, scalar, robot-type,
and scan contracts. Floating inputs must be uniformly float32 or float64, finite, colocated with
both masks and all network parameters, and candidate feasibility must be a subset of the shared
candidate-slot mask.

## Network

The network has 254,738 parameters under the frozen default configuration. Shared encoders are:

- robot: `21 -> 128 -> 64`;
- candidate: `4 -> 128 -> 64`;
- robot-candidate pair: `6 -> 128 -> 64`;
- map: four convolutional blocks with channels `4 -> 16 -> 32 -> 64 -> 64`, adaptive average
  pooling, then `64 -> 64`;
- invariant global context: pooled map, robot, and candidate embeddings, `192 -> 128 -> 64`;
- pair fusion: `256 -> 128 -> 128`;
- candidate head: `320 -> 128 -> 1`;
- private-IDLE head: `257 -> 128 -> 1`.

MLPs use `Linear`, `LayerNorm`, and `SiLU`; the CNN uses `GroupNorm` and `SiLU`. There is no
dropout, batch normalization, attention, recurrent state, robot-index embedding, candidate-index
embedding, or committed-goal history. Final scalar weights are sampled uniformly from
`[-0.001, 0.001]` and biases are zero.

Outputs are finite, differentiable unary utilities:

```text
Q_candidate: (B,R,K)
Q_idle:      (B,R)
```

They are not clamped or hard-masked. Robots with no valid real candidate still receive finite
candidate and private-IDLE utilities. Consistent robot permutations permute both output robot
axes. Consistent candidate permutations permute only the candidate-Q candidate axis; IDLE Q is
invariant.

## Matching-column replay contract

Replay stores exact matching columns `(B,R)`, not collapsed external actions. Every transition is
cloned and detached, with independent storage for current/next snapshots, matching columns,
per-robot rewards, and done flags. Columns must be in `[0,K+R-1]`, injective, feasible in the
current candidate mask, and private IDLE `K+r` may be selected only by robot `r`.

Current joint Q is gathered from the TASK-005 assembled utility matrix without invoking the exact
solver:

```text
Q_joint(s,c) = sum_r U(s)[r,c_r]
```

This gather preserves the online gradient path for the selected candidate and private-IDLE unary
utilities. Unselected unary utilities receive no direct current-action gather gradient.

## Standard Bellman objective

The frozen objective is:

```text
team_reward = reward_per_robot.sum(dim=1)
done = terminated | truncated
next_max_joint_q = max over feasible exact matchings of target_network(next_state)
td_target = team_reward + 0.99 * (~done) * next_max_joint_q
td_error = predicted_joint_q - td_target
loss = mean(td_error ** 2)
```

The entire target forward, assembly, and exact solve is under `torch.no_grad()`. The same frozen
target network selects and values the next matching. This is the canonical standard target-network
maximum; there is no online next-action selection, alternative robust loss, multi-return objective,
or clipping. A terminal or truncated transition receives exactly zero bootstrap even when its
stored next observation is post-auto-reset state.

## Joint-feasible epsilon exploration

Exploitation assembles network Q utilities and invokes the existing exact matcher. Exploration
draws i.i.d. uniform utilities over the complete assembled matrix and invokes the same exact matcher
with the same validity mask. One Bernoulli decision is drawn per batch item and the chosen matching
columns are decoded only after per-item mixing. The random-utility procedure is joint-feasible but
is not claimed to be uniform over feasible matchings. Independent per-robot epsilon decisions are
forbidden.

## Target copy contract

A target is a deep, storage-independent copy of a compatible online network, is placed in eval
mode, and has gradients disabled. Hard synchronization requires matching frozen architecture and
state keys/shapes, copies the state exactly, preserves the online state, and leaves the target
frozen. Synchronization scheduling is outside TASK-017.

## Synthetic evidence

Focused tests cover input validation, shape/dtype/device behavior, float32/float64 CPU and CUDA,
permutation equivariance, influence and gradient paths, matching-column replay, exact Bellman
arithmetic, private IDLE, joint exploration, and target independence. The diagnostic used `R=4`,
`K=32`, CPU `B=32`, and CUDA `B=256`. Both devices reported zero permutation mismatches, invalid
selected edges, duplicate matching columns, duplicate real actions, wrong private-IDLE selections,
selected-Q mismatches, target gradient tensors, and NaN/Inf values.

## Scientific limitations

The model is an additive unary factorization. Exact matching enforces exclusivity but cannot add an
explicit pairwise interaction term between selected actions. Standard target-network maximization
may overestimate; an alternative next-action selection scheme remains a future ablation. TASK-017
performed synthetic forward and backward diagnostics only: it created no update algorithm object,
performed no parameter update, saved no checkpoint, ran no real environment, and establishes no
learned-policy performance result.
