"""Axis E trainer: keep one checkpoint per evaluation point without touching any sealed source.

Pre-registration Appendix C; design from AUDIT-184 sections 6-7.

Why a wrapper and not an edit to train.py
-----------------------------------------
Every producer seals the SHA-256 of 59 source files when it is prepared (``external_run.json``
"sources", checked by ``sim2d.external_training.validate_prepared_run``), and the device journal
seals ``scripts/gpu_first_training.py`` (``validate_effective_config``). Editing either file -- even
with a default-off switch -- makes every existing producer fail validation with "source changed
after preparation", which would lock gate 3 and the held-out evaluation out of all 14 registered
producers. That was observed on 2026-11-12; the edit was reverted to the original bytes.

So this module patches the module attribute ``train.evaluate`` inside the trainer process only,
then calls the unmodified ``gpu_first_training._trainer``. ``train.train`` resolves the global name
at call time, so the wrapper runs at the single evaluation call site (the
``update % cfg.eval_interval == 0`` block). It calls the original with the same arguments, returns
its result unchanged, and only then writes a file; ``torch.save`` draws no random numbers, so the
training trajectory is the same as an unwrapped run.

The payload mirrors the best checkpoint (``model_state_dict``, ``config=asdict(cfg)``,
``eval_stats``) plus ``update``, so ``scripts/task178_heldout_eval.producer_setup`` accepts it with
``checkpoint_name='eval_uNNNN_masked_ippo_frontier.pth'``.

Evaluation call k is recorded as update ``k * eval_interval`` (the loop starts at update 1 and
evaluates when ``update % eval_interval == 0``). ``scripts/run_axis_e.py`` cross-checks every saved
``eval_stats`` against the ``metrics.csv`` eval row of that update before trusting the mapping.

Only ``exploration_mechanism == 'none'`` is accepted: other mechanisms also save an
``exploration_state_dict`` that the wrapper cannot reach.

Supervision mirrors ``resilient_training_campaign.supervise`` (WinError 5/32/33 retry on every state
write via its ``_publish``/``_receipt``, a ``trainer_exit.json`` receipt), but spawns this module's
``--trainer`` mode and records *this* script as the supervisor, so provenance stays truthful.

Runs created for axis E carry ``experiment_run.json``; ``scripts/producer_admissibility.collect``
skips them so they never enter the confirmatory producer pool.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import traceback
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim2d import iotj_training as old  # noqa: E402
from scripts import gpu_first_training as g  # noqa: E402
from scripts import resilient_training_campaign as rc  # noqa: E402

SCRIPT = Path(__file__).resolve()
EXPERIMENT_MARKER = "experiment_run.json"
EVAL_CHECKPOINT = "eval_u%04d_masked_ippo_frontier.pth"


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def is_experiment_run(run) -> bool:
    """True for runs that belong to an experiment, not to the confirmatory producer pool."""
    return (Path(run) / EXPERIMENT_MARKER).is_file()


def mark_experiment(run, *, experiment: str, purpose: str, extra: dict | None = None) -> Path:
    """Write the marker that keeps this run out of the producer pool. Must precede training."""
    run = Path(run).resolve(strict=True)
    marker = run / EXPERIMENT_MARKER
    if marker.exists():
        raise ValueError(f"{run.name} is already marked")
    if any((run / n).exists() for n in ("TRAINING_STARTED.lock", "checkpoints", "runs", "logs")):
        raise ValueError(f"{run.name} already has training outputs; mark before training")
    rc._publish(marker, {
        "experiment": experiment, "purpose": purpose, "not_a_confirmatory_producer": True,
        "wrapper": str(SCRIPT.relative_to(ROOT)), "wrapper_sha256": sha256(SCRIPT),
        "marked_at": old._now(), **(extra or {}),
    })
    return marker


def _install_eval_checkpoints():
    """Wrap ``train.evaluate`` so each evaluation also writes ``checkpoints/eval_uNNNN_...pth``."""
    import torch
    import train

    original = train.evaluate
    if getattr(original, "_axis_e_wrapped", False):
        raise RuntimeError("train.evaluate is already wrapped")
    calls = [0]

    def evaluate_and_keep(env, model, cfg, device, extra=None):
        stats = original(env, model, cfg, device, extra=extra)
        calls[0] += 1
        update = calls[0] * cfg.eval_interval
        # cwd is the run directory here (gpu_first_training._trainer chdirs before train.train).
        os.makedirs("checkpoints", exist_ok=True)
        torch.save({"model_state_dict": model.state_dict(), "config": asdict(cfg),
                    "eval_stats": stats, "update": update},
                   os.path.join("checkpoints", EVAL_CHECKPOINT % update))
        return stats

    evaluate_and_keep._axis_e_wrapped = True
    evaluate_and_keep.__wrapped__ = original
    train.evaluate = evaluate_and_keep


def _trainer(run):
    run = Path(run).resolve(strict=True)
    if not is_experiment_run(run):
        raise ValueError("the axis-E trainer only runs on runs marked with experiment_run.json")
    cfg = g.verify_training(run)
    if cfg.exploration_mechanism != "none":
        raise ValueError(f"axis E is restricted to exploration_mechanism='none', got {cfg.exploration_mechanism!r}")
    # BELOW_NORMAL so that TNNLS CPU work starting mid-run is served first (AUDIT-185 1.7). Scheduling
    # priority cannot change results: same-seed training here is bit-reproducible (AUDIT-185 1.1).
    try:
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 10)
    except Exception:  # priority is a courtesy, never a reason to fail training
        pass
    _install_eval_checkpoints()
    g._trainer(run)  # unmodified: device journal, chdir, train.train(effective)


def supervise(run) -> int:
    """Same contract as resilient_training_campaign.supervise, spawning this module's trainer."""
    run = Path(run).resolve(strict=True)
    cfg = g.verify_training(run)
    if not is_experiment_run(run):
        raise ValueError("refusing to supervise an unmarked run")
    if any((run / n).exists() for n in ("TRAINING_STARTED.lock", "runs", "logs", "checkpoints", "trainer_exit.json")):
        raise ValueError("producer already has training outputs")
    with (run / "TRAINING_LAUNCH.lock").open("x", encoding="utf-8") as f:
        f.write(old._now())
    state = {"state": "RUNNING", "pid": os.getpid(), "process_create_time": old._process_identity(os.getpid()),
             "started_at": old._now(), "heartbeat_at": old._now(), "supervisor_version": "axis_e_1"}
    rc._publish(run / "training_handle.json", {
        "pid": state["pid"], "process_create_time": state["process_create_time"], "run": str(run),
        "command": [str(SCRIPT), "--supervise", str(run)], "purpose": "exploratory_training",
        "experiment": "axis_e"})
    rc._publish(run / "job_state.json", state)
    child = None
    try:
        cmd = [sys.executable, "-B", "-u", str(SCRIPT), "--trainer", str(run)]
        with (run / "training.log").open("ab", buffering=0) as log:
            child = subprocess.Popen(cmd, cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=log,
                                     stderr=subprocess.STDOUT, creationflags=old._hidden_flags(child=True),
                                     env=old._worker_env())
        state["trainer"] = {"pid": child.pid, "process_create_time": old._process_identity(child.pid)}
        while True:
            state["heartbeat_at"] = old._now()
            try:
                state["progress"] = old._latest_metrics(old._read_metrics(run))
            except (OSError, ValueError):
                pass
            rc._publish(run / "job_state.json", state)
            try:
                code = child.wait(timeout=5)
                break
            except subprocess.TimeoutExpired:
                continue
        result = {"run": str(run), "seed": cfg.seed, "exit_code": code, "finished_at": old._now(),
                  "trainer": state["trainer"], "supervisor_pid": state["pid"],
                  "config_sha256": sha256(run / "training_config.json"), "supervisor_sha256": sha256(SCRIPT),
                  "supervisor": str(SCRIPT.relative_to(ROOT)), "basis": "direct Popen.wait return value"}
        rc._receipt(run / "trainer_exit.json", result)
        state.update(state="COMPLETE" if code == 0 else "FAILED", exit_code=code,
                     finished_at=result["finished_at"], exit_code_hex=f"0x{code & 0xffffffff:08X}")
        rc._publish(run / "job_state.json", state)
        return code
    except BaseException as exc:
        traceback.print_exc()
        rc._publish(run / "job_state.json", dict(state, state="UNKNOWN" if child else "FAILED",
                                                 error=repr(exc), finished_at=old._now()))
        return 1


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("--trainer", "--supervise"):
        raise SystemExit("usage: axis_e_trainer.py (--trainer|--supervise) RUN_DIR")
    if sys.argv[1] == "--trainer":
        _trainer(sys.argv[2])
        raise SystemExit(0)
    raise SystemExit(supervise(sys.argv[2]))
