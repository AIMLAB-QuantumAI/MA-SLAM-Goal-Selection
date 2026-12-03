from __future__ import annotations

import sys

import pytest

from sim2d import training_monitor


class _DisplayHandle:
    def __init__(self, display_id, updates):
        self.display_id = display_id
        self.updates = updates

    def update(self, value):
        self.updates.append(value)


class _DisplayRecorder:
    def __init__(self, *, return_handle=True):
        self.initial = []
        self.updates = []
        self.return_handle = return_handle

    def display(self, value, *, display_id):
        handle = _DisplayHandle(display_id, [])
        self.initial.append((display_id, value, handle))
        return handle if self.return_handle else None

    def update_display(self, value, *, display_id):
        self.updates.append(display_id)
        for current_id, _, handle in self.initial:
            if current_id == display_id:
                handle.update(value)
                return
        raise AssertionError(f"unknown display id: {display_id}")


def _install_display(monkeypatch, *, return_handle=True):
    recorder = _DisplayRecorder(return_handle=return_handle)
    import IPython.display

    monkeypatch.setattr(IPython.display, "display", recorder.display)
    monkeypatch.setattr(IPython.display, "update_display", recorder.update_display)
    monkeypatch.setattr(IPython.display, "clear_output", lambda *a, **k: pytest.fail("monitor must not clear output"))
    monkeypatch.setitem(sys.modules, "IPython.display", IPython.display)
    return recorder


def _status(metrics, *, state="RUNNING", log="step", latest=None):
    latest = latest or {"train": {}, "eval": {}}
    return {
        "run": "fixture-run",
        "state": state,
        "exit_code": None,
        "metrics": metrics,
        "latest": latest,
        "log_tail": log,
    }


def _row(update=1, mode="train", **values):
    return {"update": update, "mode": mode, **values}


def test_watch_creates_persistent_displays_and_does_not_update_unchanged_metrics(monkeypatch, tmp_path):
    recorder = _install_display(monkeypatch)
    import matplotlib.pyplot as plt
    from matplotlib.axes import Axes

    original_subplots = plt.subplots
    tracked_axes = []

    def track_subplots(*args, **kwargs):
        figure, axes = original_subplots(*args, **kwargs)
        tracked_axes.extend(axes.flat)
        return figure, axes

    original_clear = Axes.clear

    def reject_reclear(axis, *args, **kwargs):
        if axis in tracked_axes:
            pytest.fail("monitor must reuse initialized axes")
        return original_clear(axis, *args, **kwargs)

    monkeypatch.setattr(plt, "subplots", track_subplots)
    monkeypatch.setattr(Axes, "clear", reject_reclear)
    statuses = [
        _status([_row(1, coverage=0.25, reward=2.0)]),
        _status([_row(1, coverage=0.25, reward=2.0)]),
        _status([_row(1, coverage=0.25, reward=2.0)], log="new log line"),
    ]
    monkeypatch.setattr(training_monitor.time, "sleep", lambda _: None)

    result = training_monitor.watch_training(
        tmp_path, max_polls=3, read_status=lambda _: statuses.pop(0)
    )

    assert result["log_tail"] == "new log line"
    assert len(recorder.initial) == 2
    graph_id, figure, graph_handle = recorder.initial[0]
    status_id, _, status_handle = recorder.initial[1]
    assert graph_id != status_id
    assert len(graph_handle.updates) == 0
    assert len(status_handle.updates) == 1
    assert recorder.updates == [status_id]
    assert len(figure.axes) == 6
    assert len(figure.axes[0].lines) == 2  # stable train/eval artists
    assert list(figure.axes[0].lines[0].get_xdata()) == [1.0]
    assert list(figure.axes[0].lines[0].get_ydata()) == [0.25]


def test_watch_updates_existing_artists_only_when_finite_metric_rows_change(monkeypatch, tmp_path):
    recorder = _install_display(monkeypatch)
    statuses = [
        _status([_row(1, coverage=0.2, reward=float("nan"))], latest={"train": {"update": 1, "coverage": 0.2}, "eval": {}}),
        _status([
            _row(1, coverage=0.2, reward=float("nan")),
            _row(2, coverage=0.4, reward=3.0),
            _row(3, coverage="missing", policy_loss=float("inf")),
        ], latest={"train": {"update": 2, "coverage": 0.4, "reward": 3.0}, "eval": {}}),
    ]
    monkeypatch.setattr(training_monitor.time, "sleep", lambda _: None)

    training_monitor.watch_training(
        tmp_path, max_polls=2, read_status=lambda _: statuses.pop(0)
    )

    figure = recorder.initial[0][1]
    graph_handle = recorder.initial[0][2]
    status_handle = recorder.initial[1][2]
    assert len(graph_handle.updates) == 1
    assert len(figure.axes[0].lines) == 2
    assert list(figure.axes[0].lines[0].get_xdata()) == [1.0, 2.0]
    assert list(figure.axes[0].lines[0].get_ydata()) == [0.2, 0.4]
    assert list(figure.axes[1].lines[0].get_ydata()) == [3.0]
    assert len(status_handle.updates) == 1  # only the new log tail


def test_watch_uses_unique_display_ids_per_invocation_and_stops_on_prepared_run(monkeypatch, tmp_path):
    recorder = _install_display(monkeypatch)
    starts = []

    def read_status(run):
        starts.append(run)
        return _status([], state="PREPARED", log="not started")

    first = training_monitor.watch_training(tmp_path, max_polls=3, read_status=read_status)
    second = training_monitor.watch_training(tmp_path, max_polls=3, read_status=read_status)

    assert first["state"] == second["state"] == "PREPARED"
    assert len(starts) == 2
    ids = [item[0] for item in recorder.initial]
    assert len(set(ids)) == len(ids)


def test_watch_returns_last_status_when_interrupted_without_touching_training(monkeypatch, tmp_path):
    recorder = _install_display(monkeypatch)
    calls = []
    last = _status([_row(1, coverage=0.5)])

    def read_status(run):
        calls.append(run)
        if len(calls) == 1:
            return last
        raise KeyboardInterrupt

    monkeypatch.setattr(training_monitor.time, "sleep", lambda _: None)
    result = training_monitor.watch_training(tmp_path, read_status=read_status, max_polls=3)

    assert result is last
    assert len(calls) == 2
    assert len(recorder.initial) == 2
    assert not (tmp_path / "TRAINING_STARTED.lock").exists()
    assert not (tmp_path / "job_state.json").exists()


def test_watch_renders_both_bounded_logs_heartbeat_and_native_failed_exit(monkeypatch, tmp_path):
    recorder = _install_display(monkeypatch)
    wrapper_log = "\n".join([f"wrapper line {index}" for index in range(35)] + ["wrapper <fault>"])
    trainer_log = "\n".join([f"trainer line {index}" for index in range(35)] + ["trainer & actual failure"])
    failed = _status([], state="FAILED", log=wrapper_log)
    failed.update(
        exit_code=0xC0000005,
        exit_code_hex="0xC0000005",
        exit_code_signed=-1073741819,
        heartbeat_at="2026-11-04T00:10:00Z",
        trainer={"pid": 321, "process_create_time": 123.5},
        trainer_liveness="LIVE",
        trainer_log_path="run/logs/session/train.log",
        trainer_log_tail=trainer_log,
    )

    result = training_monitor.watch_training(tmp_path, read_status=lambda _: failed)

    assert result["state"] == "FAILED"
    status_html = recorder.initial[1][1].data
    assert "wrapper training.log tail:" in status_html
    assert "trainer log tail (run/logs/session/train.log):" in status_html
    assert "last wrapper heartbeat: 2026-11-04T00:10:00Z" in status_html
    assert "trainer: pid=321 process_create_time=123.5" in status_html
    assert "trainer liveness: LIVE" in status_html
    assert "exit_code_hex: 0xC0000005" in status_html
    assert "exit_code_signed: -1073741819" in status_html
    assert "&lt;fault&gt;" in status_html and "trainer &amp; actual failure" in status_html
    assert "wrapper <fault>" not in status_html
    assert "wrapper line 5" not in status_html and "wrapper line 6" in status_html
    assert "trainer line 5" not in status_html and "trainer line 6" in status_html


@pytest.mark.parametrize("state", ["LOST", "UNKNOWN"])
def test_watch_stops_for_lost_or_unknown_wrapper_state(monkeypatch, tmp_path, state):
    _install_display(monkeypatch)
    calls = []

    def read_status(run):
        calls.append(run)
        return _status([], state=state)

    monkeypatch.setattr(training_monitor.time, "sleep", lambda _: pytest.fail("terminal state must stop polling"))
    result = training_monitor.watch_training(tmp_path, read_status=read_status, max_polls=3)

    assert result["state"] == state
    assert len(calls) == 1


def test_watch_updates_by_display_id_when_initial_display_returns_none(monkeypatch, tmp_path):
    recorder = _install_display(monkeypatch, return_handle=False)
    statuses = [
        _status([_row(1, coverage=0.1)]),
        _status([_row(1, coverage=0.1)], log="new status"),
    ]
    monkeypatch.setattr(training_monitor.time, "sleep", lambda _: None)

    result = training_monitor.watch_training(
        tmp_path, max_polls=2, read_status=lambda _: statuses.pop(0)
    )

    assert result["log_tail"] == "new status"
    assert len(recorder.initial) == 2
    assert recorder.updates == [recorder.initial[1][0]]


def test_watch_lazy_default_reader_and_invalid_poll_settings(monkeypatch, tmp_path):
    recorder = _install_display(monkeypatch)
    from sim2d import iotj_training

    monkeypatch.setattr(iotj_training, "read_training_status", lambda run: _status([], state="COMPLETE"))
    result = training_monitor.watch_training(tmp_path, max_polls=3)
    assert result["state"] == "COMPLETE"
    assert len(recorder.initial) == 2
    for value in (0, -1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            training_monitor.watch_training(tmp_path, poll_seconds=value, max_polls=1)
