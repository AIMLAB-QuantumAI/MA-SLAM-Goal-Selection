"""Fresh re-run of the `none` / seed 13 producer using the resilient campaign supervisor.

Why: the first attempt (runs/active_exploration/iotj_training/20261110_152311_5422bec53558) finished
training (metrics.csv reaches update 100, both checkpoints written) but its supervisor died with
WinError 5 while atomically replacing job_state.json, so it has no `trainer_exit.json` and its
state is RUNNING/unverified. Per the project's integrity rule -- and the 2026-11-04 seed-7
precedent, where 20261104_174310_646b3aee7af9 stayed UNKNOWN and was replaced by a fresh
20261105_020801_2626ae18e828 -- an unverified exit is never reinterpreted as COMPLETE.

`scripts/gpu_first_training.launch_training` (used by run_multiseed_exploration.py) has no
WinError 5/32/33 retry; `scripts/resilient_training_campaign.write_state` does (9 attempts,
exponential backoff). So this redo goes through the resilient campaign path.

The failed run directory is left untouched for the record.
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
from scripts import resilient_training_campaign as campaign  # noqa: E402

CAMPAIGN_ROOT = ROOT / "runs/active_exploration/iotj_training"
STATE_PATH = ROOT / "runs/active_exploration/iotj_none_s13_redo_state.json"

TEAM = 16
TRACK = "density_matched"
SEED = 13
MECHANISM = "none"
TOTAL_UPDATES = 100
ROLLOUT_STEPS = 128
MAX_EPISODE_STEPS = 1200
POLL_SECONDS = 15
TIMEOUT_SECONDS = 6 * 3600

MAP_ROOT = default_large_map_root()
SELECTION = {"team_size": TEAM, "track": TRACK, "profile": TEAM}
MAP_OPTIONS = selected_options(MAP_ROOT, TEAM)

SUPERSEDES = "20261110_152311_5422bec53558"


def _write_state(state):
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    options = old.research_training_options(TEAM, seed=SEED,
                                            agent_budget=TEAM * TOTAL_UPDATES * ROLLOUT_STEPS, cuda=True)
    options.update(total_updates=TOTAL_UPDATES, rollout_steps=ROLLOUT_STEPS,
                   max_episode_steps=MAX_EPISODE_STEPS, eval_interval=10, num_eval_episodes=3,
                   ppo_epochs=4, minibatch_size=512, lr=3e-4, exploration_mechanism=MECHANISM)

    state = {"started_at": old._now(), "seed": SEED, "mechanism": MECHANISM,
             "supersedes": SUPERSEDES,
             "reason": "first attempt had unverified exit (WinError 5 in job_state.json replace); "
                       "training had reached update 100 but no trainer_exit.json was written",
             "supervisor": "resilient_training_campaign (has WinError 5/32/33 retry)",
             "stage": "preparing"}
    _write_state(state)

    run = g.prepare_training(options, MAP_OPTIONS, CAMPAIGN_ROOT, SELECTION, enabled=True)
    state["run"] = str(run)
    state["stage"] = "campaign_create"
    _write_state(state)

    camp = campaign.create_campaign([run], enabled=True)
    state["campaign"] = str(camp)
    state["stage"] = "launching"
    _write_state(state)

    campaign.launch_campaign(camp, enabled=True, interpreter=sys.executable)
    state["stage"] = "running"
    _write_state(state)

    start = time.time()
    while True:
        try:
            report = campaign.read_campaign(camp)
        except (OSError, ValueError) as exc:
            report = {"state": f"READ_ERROR: {exc}"}
        state["campaign_state"] = report.get("state")
        state["runs"] = report.get("runs")
        _write_state(state)
        if report.get("state") in ("COMPLETE", "FAILED"):
            break
        if time.time() - start > TIMEOUT_SECONDS:
            state["campaign_state"] = "TIMEOUT"
            _write_state(state)
            break
        time.sleep(POLL_SECONDS)

    state["finished_at"] = old._now()
    state["stage"] = "done"
    _write_state(state)
    return 0 if state.get("campaign_state") == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
