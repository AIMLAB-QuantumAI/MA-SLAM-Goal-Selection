# Persistent active-exploration 3D queue

This directory is the one canonical queue authorized on 2026-07-23. Never create a second queue or
rebuild completed items. Run commands from the repository root with `python -B`:

```text
python -B isaac_marl/tools/autonomy/queue_cli.py status
python -B isaac_marl/tools/autonomy/queue_cli.py next
python -B isaac_marl/tools/autonomy/queue_cli.py claim <item>
python -B isaac_marl/tools/autonomy/queue_cli.py complete <item> --status PASS --log <path>
python -B isaac_marl/tools/autonomy/queue_cli.py verify
python -B isaac_marl/tools/autonomy/queue_cli.py resume
python -B isaac_marl/tools/autonomy/queue_cli.py authorize-resume --authority <text> --reason <text>
```

`resume` is heartbeat-only and never clears a terminal state. After a new direct authorization,
`authorize-resume` may append one `QUEUE_RESUMED` event only when the queue is `BLOCKED`, inactive,
and has a recorded hard blocker. It is refused for `ACTIVE` and `COMPLETE` queues. The authority and
reason are stored in the hash-chained event; no historical event is edited.

The queue is staged rather than speculative. AUTO-000 and TERRA-019A2 are seeded. A resolved
TERRA-019A2 diagnosis enqueues exactly one diagnosis-named TERRA-019A3 repair; only its PASS enqueues
TERRA-019B. Subsequent PASS transitions enqueue ENVOY-020, SCRIBE-020A, PILOT-020, TERRA-021,
PILOT-021, SCRIBE-021, up to three evidence-triggered PILOT-022 single changes, EVAL-023, and
AUTO-999. This keeps unknown repair classes and evidence-triggered algorithm changes out of the
ledger until evidence exists while preserving the authorized program order.

The current item is verified, claimed atomically, logged before implementation, executed under its
role's exclusive ownership, classified from persisted evidence, and completed before another item
is readied. Parallel writers and parallel role work are forbidden.

## Canonical continuation point

TASK-019A1 is preserved `PARTIAL`: one Isaac process, 978 PhysX steps, four initialized
articulations, eight wheel IDs, live RayCaster/contact data, two decisions, 242 nonzero command
ticks, occupancy growth, matching/TASK-017 compatibility, five figures, and only
`0.00032366285871765526 m` maximum root displacement. TERRA-019A2 is therefore a diagnostic-only
wheel-ground/base-coupling item; it may not change production drive behavior.

## Figure and video evidence policy

Figures and videos are derived only from persisted traces, metrics, checkpoints, and frames. The
first real run is immutable. No state-changing interpolation, hidden smoothing, regression omission,
or reordered chronological segment is allowed.

Physical diagnosis creates the four prescribed wheel/contact plots. Full physical qualification
creates its five diagnostic figures and `physical_backend_qualification.mp4`. Training telemetry
creates the ten prescribed figure artifacts plus chronological, best-so-far validation, and final
validation MP4s. Chronological milestones are episode 0, 10%, 25%, 50%, 75%, and 100% of the frozen
budget. Best-so-far footage is labelled as validation selection and includes episode 0 plus each
predeclared-tolerance improvement; if none improves, it includes episode 0 and final and says so.

Every MP4 has a `video_manifest.json` containing checkpoint/metric/frame hashes, scenario/seed and
camera, resolution/FPS/codec, frame count/duration, output bytes/hash, classification, and
limitations. Raw frames or a deterministic frame archive are retained. H.264 at 1920x1080 is
preferred; 1280x720 at 20 or 30 FPS is the minimum.
