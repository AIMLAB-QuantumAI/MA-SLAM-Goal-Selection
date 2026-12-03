"""Persistent, read-only notebook monitor for an existing isolated training run."""
from __future__ import annotations

import html
import math
import sys
import time
import uuid


_FIELDS = ("coverage", "reward", "policy_loss", "value_loss", "entropy", "approx_kl")
_MODES = ("train", "eval")
_TERMINAL_STATES = {"PREPARED", "COMPLETE", "FAILED", "LOST", "UNKNOWN"}


def _metric_series(status):
    series = {(field, mode): [] for field in _FIELDS for mode in _MODES}
    rows = status.get("metrics", ()) if isinstance(status, dict) else ()
    if not isinstance(rows, (list, tuple)):
        return {key: () for key in series}
    for row in rows:
        if not isinstance(row, dict) or row.get("mode") not in _MODES:
            continue
        try:
            update = float(row["update"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(update):
            continue
        mode = row["mode"]
        for field in _FIELDS:
            try:
                value = float(row[field])
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if math.isfinite(value):
                series[(field, mode)].append((update, value))
    return {key: tuple(points) for key, points in series.items()}


def _status_text(status):
    run = status.get("run", "unknown")
    state = status.get("state", "UNKNOWN")
    exit_code = status.get("exit_code")
    exit_code_hex = status.get("exit_code_hex")
    exit_code_signed = status.get("exit_code_signed")
    latest = status.get("latest", {})
    observation = status.get("observation")
    lines = [f"run: {run}", f"state: {state}    exit_code: {exit_code}"]
    if exit_code_hex is not None or exit_code_signed is not None:
        lines.append(f"exit_code_hex: {exit_code_hex}    exit_code_signed: {exit_code_signed}")
    heartbeat = status.get("heartbeat_at")
    trainer = status.get("trainer")
    trainer_liveness = status.get("trainer_liveness")
    if heartbeat is not None:
        lines.append(f"last wrapper heartbeat: {heartbeat}")
    if isinstance(trainer, dict):
        lines.append(
            "trainer: "
            f"pid={trainer.get('pid', 'unknown')} "
            f"process_create_time={trainer.get('process_create_time', 'unknown')}"
        )
    if trainer_liveness is not None:
        lines.append(f"trainer liveness: {trainer_liveness}")
    for mode in _MODES:
        values = latest.get(mode, {}) if isinstance(latest, dict) else {}
        lines.append(f"latest {mode}: {values if values else 'no data'}")
    if observation:
        lines.append(str(observation))
    wrapper_log = (status.get("log_tail") or "").splitlines()[-30:]
    trainer_log = (status.get("trainer_log_tail") or "").splitlines()[-30:]
    if trainer_log:
        if wrapper_log and wrapper_log != trainer_log:
            lines.append("wrapper training.log tail:")
            lines.extend(wrapper_log)
        path = status.get("trainer_log_path") or "path unavailable"
        lines.append(f"trainer log tail ({path}):")
        lines.extend(trainer_log)
    elif wrapper_log:
        lines.append("training log tail:")
        lines.extend(wrapper_log)
    return "\n".join(lines)


def _make_figure(plt):
    fig, axes = plt.subplots(2, 3, figsize=(14, 7), dpi=100)
    lines = {}
    for ax, field in zip(axes.flat, _FIELDS):
        ax.set_title(field)
        ax.set_xlabel("update")
        ax.grid(True, alpha=0.2)
        for mode in _MODES:
            (line,) = ax.plot([], [], label=mode)
            lines[(field, mode)] = line
        ax.legend()
    fig.tight_layout()
    return fig, axes, lines


def watch_training(run, poll_seconds=2, max_polls=None, *, read_status=None):
    """Watch an existing run without starting, signaling, or changing training.

    The two notebook displays use per-invocation display IDs. Plot artists are
    created once and updated only when finite metric data changes; the status
    panel can update independently when logs or lifecycle state change.
    """
    if (type(poll_seconds) not in (int, float) or not math.isfinite(poll_seconds) or poll_seconds <= 0
            or (max_polls is not None and (type(max_polls) is not int or max_polls < 1))):
        raise ValueError("invalid poll settings")

    from IPython.display import HTML, display, update_display
    import matplotlib.pyplot as plt

    if read_status is None:
        from sim2d.iotj_training import read_training_status

        read_status = read_training_status

    token = uuid.uuid4().hex
    graph_id = f"training-monitor-graph-{token}"
    status_id = f"training-monitor-status-{token}"
    fig, axes, lines = _make_figure(plt)
    graph_displayed = False
    status_displayed = False
    previous_series = None
    previous_status = None
    status = None
    try:
        limit = max_polls if max_polls is not None else sys.maxsize
        for index in range(limit):
            try:
                status = read_status(run)
            except KeyboardInterrupt:
                break

            series = _metric_series(status)
            graph_changed = series != previous_series
            if graph_changed:
                for key, points in series.items():
                    line = lines[key]
                    line.set_data(
                        [point[0] for point in points],
                        [point[1] for point in points],
                    )
                    field = key[0]
                    ax = axes.flat[_FIELDS.index(field)]
                    ax.relim()
                    ax.autoscale_view()
                if not graph_displayed:
                    display(fig, display_id=graph_id)
                    graph_displayed = True
                else:
                    update_display(fig, display_id=graph_id)
                previous_series = series

            rendered_status = _status_text(status)
            if rendered_status != previous_status:
                payload = HTML(
                    "<pre style='white-space:pre-wrap;height:9em;overflow:auto;margin:0'>"
                    + html.escape(rendered_status)
                    + "</pre>"
                )
                if not status_displayed:
                    display(payload, display_id=status_id)
                    status_displayed = True
                else:
                    update_display(payload, display_id=status_id)
                previous_status = rendered_status

            if status.get("state") in _TERMINAL_STATES:
                break
            if index + 1 < limit:
                try:
                    time.sleep(poll_seconds)
                except KeyboardInterrupt:
                    break
    finally:
        plt.close(fig)
    return status
