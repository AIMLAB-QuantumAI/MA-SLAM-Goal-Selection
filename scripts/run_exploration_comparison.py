"""Sequential GPU-first smoke test + none/mean_only/random_tilt/ensemble_ucb comparison campaign.

Driven in background by the coordinator with explicit user authorization (2026-11-09).
Mirrors notebooks/06_train_external_maps.ipynb's own Q_OPTIONS/Q_SELECTION/Q_MAP_OPTIONS
construction (cell `iotj-settings`) exactly, so these runs are directly comparable to the
existing seed7 GPU_RUN already used throughout TASK-162~173.
Progress for notebook consumption is written to STATE_PATH.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim2d import iotj_training as old  # noqa: E402
from sim2d.iotj_workflow import selected_options  # noqa: E402
from sim2d.map_sources_industrial import default_large_map_root  # noqa: E402
from scripts import gpu_first_training as g  # noqa: E402

CAMPAIGN_ROOT = ROOT / "runs/active_exploration/iotj_training"
STATE_PATH = ROOT / "runs/active_exploration/iotj_exploration_comparison_state.json"

TEAM = 16
TRACK = "density_matched"
SEED = 7
TOTAL_UPDATES = 100
ROLLOUT_STEPS = 128
MAX_EPISODE_STEPS = 1200
SMOKE_UPDATES = 2
POLL_SECONDS = 10
TIMEOUT_SECONDS = 6 * 3600

MAP_ROOT = default_large_map_root()
SELECTION = {"team_size": TEAM, "track": TRACK, "profile": TEAM}
MAP_OPTIONS = selected_options(MAP_ROOT, TEAM)


def _write_state(state):
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _base_options(total_updates):
    agent_budget = TEAM * total_updates * ROLLOUT_STEPS
    o = old.research_training_options(TEAM, seed=SEED, agent_budget=agent_budget, cuda=True)
    o.update(total_updates=total_updates, rollout_steps=ROLLOUT_STEPS, max_episode_steps=MAX_EPISODE_STEPS,
              eval_interval=10, num_eval_episodes=3, ppo_epochs=4, minibatch_size=512, lr=3e-4)
    return o


def _wait_for_run(run, label, state):
    start = time.time()
    while True:
        job_path = run / "job_state.json"
        if job_path.is_file():
            try:
                job = json.loads(job_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                job = {}
            state["stages"][label]["job_state"] = job.get("state")
            state["stages"][label]["progress"] = job.get("progress")
            _write_state(state)
            if job.get("state") in ("COMPLETE", "FAILED"):
                return job
        if time.time() - start > TIMEOUT_SECONDS:
            state["stages"][label]["job_state"] = "TIMEOUT"
            _write_state(state)
            return {"state": "TIMEOUT"}
        time.sleep(POLL_SECONDS)


def _run_one(label, exploration_overrides, total_updates, state):
    state["stages"][label] = {"stage": "preparing", "job_state": None}
    _write_state(state)
    options = _base_options(total_updates)
    options.update(exploration_overrides)
    run = g.prepare_training(options, MAP_OPTIONS, CAMPAIGN_ROOT, SELECTION, enabled=True)
    state["stages"][label]["run"] = str(run)
    state["stages"][label]["stage"] = "launching"
    _write_state(state)
    g.launch_training(run, enabled=True, interpreter=sys.executable)
    state["stages"][label]["stage"] = "running"
    _write_state(state)
    job = _wait_for_run(run, label, state)
    state["stages"][label]["stage"] = "done"
    state["stages"][label]["final_job_state"] = job.get("state")
    _write_state(state)
    return job.get("state") == "COMPLETE", run


def main():
    state = {"started_at": old._now(), "seed": SEED, "team": TEAM, "stages": {}}
    _write_state(state)

    ok, smoke_run = _run_one("smoke_ensemble_ucb", {"exploration_mechanism": "ensemble_ucb"}, SMOKE_UPDATES, state)
    state["smoke_passed"] = ok
    state["smoke_run"] = str(smoke_run)
    _write_state(state)
    if not ok:
        state["final_state"] = "SMOKE_FAILED_ABORTED_COMPARISON"
        _write_state(state)
        return 1

    variants = [
        ("none", {"exploration_mechanism": "none"}),
        ("mean_only", {"exploration_mechanism": "mean_only"}),
        ("random_tilt", {"exploration_mechanism": "random_tilt"}),
        ("ensemble_ucb", {"exploration_mechanism": "ensemble_ucb"}),
    ]
    results = {}
    for label, overrides in variants:
        ok, run = _run_one(f"full_{label}", overrides, TOTAL_UPDATES, state)
        results[label] = {"ok": ok, "run": str(run)}
        state["results"] = results
        _write_state(state)

    state["final_state"] = "ALL_DONE"
    state["finished_at"] = old._now()
    _write_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
