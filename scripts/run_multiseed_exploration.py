"""Multi-seed training campaign for the two winning exploration configs (TMC statistical validity).

Authorized by the user on 2026-11-10 ("저널 확장 수준까지 계속 연구를 향상", background training with
notebook monitoring). Seed 7 is already done for all four mechanisms by
scripts/run_exploration_comparison.py; this adds seeds 13 and 29 for the two configs that matter
(`ensemble_ucb` and the `none` control) so each has 3 independent training seeds.

Mirrors notebooks/06_train_external_maps.ipynb cell `iotj-settings` exactly, same as
run_exploration_comparison.py, so every run is directly comparable.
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
STATE_PATH = ROOT / "runs/active_exploration/iotj_multiseed_state.json"

TEAM = 16
TRACK = "density_matched"
TOTAL_UPDATES = 100
ROLLOUT_STEPS = 128
MAX_EPISODE_STEPS = 1200
POLL_SECONDS = 15
TIMEOUT_SECONDS = 6 * 3600

# seed 7 is already complete for both mechanisms; add two more independent training seeds.
NEW_SEEDS = (13, 29)
MECHANISMS = ("ensemble_ucb", "none")

MAP_ROOT = default_large_map_root()
SELECTION = {"team_size": TEAM, "track": TRACK, "profile": TEAM}
MAP_OPTIONS = selected_options(MAP_ROOT, TEAM)


def _write_state(state):
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _options(seed, mechanism):
    agent_budget = TEAM * TOTAL_UPDATES * ROLLOUT_STEPS
    o = old.research_training_options(TEAM, seed=seed, agent_budget=agent_budget, cuda=True)
    o.update(total_updates=TOTAL_UPDATES, rollout_steps=ROLLOUT_STEPS, max_episode_steps=MAX_EPISODE_STEPS,
             eval_interval=10, num_eval_episodes=3, ppo_epochs=4, minibatch_size=512, lr=3e-4,
             exploration_mechanism=mechanism)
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


def _run_one(label, seed, mechanism, state):
    state["stages"][label] = {"stage": "preparing", "seed": seed, "mechanism": mechanism, "job_state": None}
    _write_state(state)
    run = g.prepare_training(_options(seed, mechanism), MAP_OPTIONS, CAMPAIGN_ROOT, SELECTION, enabled=True)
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
    state = {"started_at": old._now(), "team": TEAM, "new_seeds": list(NEW_SEEDS),
             "mechanisms": list(MECHANISMS), "note": "seed 7 already complete via run_exploration_comparison.py",
             "stages": {}}
    _write_state(state)

    results = {}
    for seed in NEW_SEEDS:
        for mechanism in MECHANISMS:
            label = f"{mechanism}_s{seed}"
            ok, run = _run_one(label, seed, mechanism, state)
            results[label] = {"ok": ok, "run": str(run), "seed": seed, "mechanism": mechanism}
            state["results"] = results
            _write_state(state)

    state["final_state"] = "ALL_DONE"
    state["finished_at"] = old._now()
    _write_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
