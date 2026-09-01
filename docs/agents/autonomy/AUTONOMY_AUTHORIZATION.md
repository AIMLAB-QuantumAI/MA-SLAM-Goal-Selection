# Active-exploration 3D autonomy authorization

Status: **APPROVED**  
Effective: `2026-07-23T02:49:44+09:00`  
Source: direct advance user authorization for the persistent 3D research program.

This record authorizes one sequential Codex process to maintain and execute the queue in this
directory without requesting approval between queue items. The process may assume the
ORCHESTRATOR, TERRA, ENVOY, PILOT, and SCRIBE roles sequentially, but only one item and one writer
may be active at a time. Each item remains limited to its declared `authorized_paths` and one
coherent change.

The authorization includes project-owned code changes within an item's scope; Isaac Sim, PhysX,
CUDA, physical qualification, training, validation, final evaluation, rendering, checkpointing,
and video encoding; long foreground jobs after the physical-backend gate; automatic resume; and up
to three diagnosis -> single-fix -> requalification cycles for one physical blocker class. If no
MP4 encoder is available, only `imageio-ffmpeg` may be installed into the active Isaac Lab Python
environment, with its command and version recorded and without dependency-file changes.

This approval supersedes only the earlier prohibition on long training/long commands and C7 v1's
render-only, kinematic-pose-reflection assumption. It does not rewrite C7 v1; physical execution is
defined separately by approved C7 v2.

The following safeguards remain mandatory:

- `environment/**` is immutable third-party upstream; it may not receive created, changed, moved,
  deleted, cached, converted, or generated files.
- Historical logs, results, failed runs, checkpoints, and experiments are append-only evidence and
  may never be overwritten or deleted.
- No new learning or performance claim may use `marl_explore.ExploreMARLEnv`; TASK-018/EXP-004 is
  immutable 2D algorithmic-smoke evidence only, and its checkpoint is never a 3D initialization.
- Held-out paths/results remain unread during training and checkpoint selection. They are used once,
  after architecture, reward, schedule, and selected checkpoint are frozen.
- Failures, repairs, commands, figures, videos, and negative results are recorded honestly.

The queue stops only for: vendor-integrity change; required historical overwrite/deletion;
Isaac/CUDA unavailable after one toolchain diagnosis; physical driving unresolved after three
single-fix cycles; a necessary but unapproved frozen-contract change with no adapter; the same cause
failing more than three consecutive items; unsafe disk headroom; an invalid environment action,
applied NaN/Inf optimizer step, or irrecoverably invalid checkpoint; or queue/event hashes that
cannot be reconstructed without guessing. Poor performance, plateau, collisions, and negative
results are not hard stops.

