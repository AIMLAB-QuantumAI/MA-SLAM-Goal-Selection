# TASK-150 persistent training monitor contract

## Objective

Replace the notebook's repeatedly rebuilt training plot with a bounded, reconnectable monitor whose output stays visually stable while a selected run is watched.

## API

`sim2d.training_monitor.watch_training(run, poll_seconds=2, max_polls=None, *, read_status=None)` returns the last status read, or `None` if interrupted before the first successful read. If `read_status` is omitted, the function lazily imports `sim2d.iotj_training.read_training_status`.

## Behavior contract

- Monitoring is read-only and attaches to the exact `run` argument. It does not create training state, start a child, send process signals, or mutate run files.
- One figure, six axes, and one train/eval line artist per metric are created per invocation. Each artist is updated in place from finite `update` and selected metric pairs only; missing and non-finite values are omitted without filling zeros.
- The graph display has one unique ID per invocation and is updated only when plotted metric data changes. The status/log panel has its own unique ID, fixed 9em viewport, and scrolls independently; it is updated only when its rendered run, state, native exit details, latest scalars, observation, wrapper/trainer log tails, trainer identity/liveness, or heartbeat timestamp changes.
- Display dimensions/layout are initialized once. Monitoring never clears all notebook output, recreates axes, re-displays another figure per poll, or leaves a live figure to be implicitly rendered after return.
- `PREPARED`, `COMPLETE`, `FAILED`, `LOST`, and `UNKNOWN` stop polling. `KeyboardInterrupt` stops the monitor and returns the latest status; it does not stop or restart training.
- `max_polls` is available for bounded use; `poll_seconds` must be finite and positive, and `max_polls` must be a positive integer when supplied.

## Verification boundary

The focused CPU fixture suite checks display identity/update behavior, data filtering, status-only refresh, terminal stopping, interrupted monitoring, lazy reader loading, and absence of monitor-created training state. It uses synthetic status dictionaries and mocked IPython displays. It does not establish actual training progress, notebook rendering in a live kernel, or scientific performance.
