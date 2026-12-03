"""Seed expansion after the Gate-3 futility verdict (pre-registration Appendix B).

Adds training seeds 31, 37, 41, 43 (the next four primes above 29) for both mechanisms
`ensemble_ucb` and `none`, giving 7 independent training seeds per mechanism:
7, 13, 29, 31, 37, 41, 43.

Seeds were fixed in Appendix B.2 of
docs/research/proposal/20261110_tmc_confirmatory_preregistration.md BEFORE any result was seen,
so post-hoc seed selection is impossible.

Launches through `scripts/resilient_training_campaign.py` only -- Appendix A.5 recorded that
`gpu_first_training.launch_training` lacks the WinError 5/32/33 retry and can leave a finished
run with an unverified exit code. `create_campaign` forbids duplicate seeds inside one campaign,
so each mechanism gets its own campaign and the two campaigns run sequentially to avoid GPU
contention.

All other settings match the existing six producers exactly; changing any of them would break
pairing with seeds 7/13/29.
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
STATE_PATH = ROOT / "runs/active_exploration/iotj_seed_expansion_state.json"

TEAM = 16
TRACK = "density_matched"
TOTAL_UPDATES = 100
ROLLOUT_STEPS = 128
MAX_EPISODE_STEPS = 1200
POLL_SECONDS = 30
TIMEOUT_SECONDS = 10 * 3600

NEW_SEEDS = (31, 37, 41, 43)   # Appendix B.2: next four primes above 29
MECHANISMS = ("ensemble_ucb", "none")

MAP_ROOT = default_large_map_root()
SELECTION = {"team_size": TEAM, "track": TRACK, "profile": TEAM}
MAP_OPTIONS = selected_options(MAP_ROOT, TEAM)


def _write_state(state):
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _options(seed, mechanism):
    agent_budget = TEAM * TOTAL_UPDATES * ROLLOUT_STEPS
    o = old.research_training_options(TEAM, seed=seed, agent_budget=agent_budget, cuda=True)
    o.update(total_updates=TOTAL_UPDATES, rollout_steps=ROLLOUT_STEPS,
             max_episode_steps=MAX_EPISODE_STEPS, eval_interval=10, num_eval_episodes=3,
             ppo_epochs=4, minibatch_size=512, lr=3e-4, exploration_mechanism=mechanism)
    return o


def _run_campaign(mechanism, state):
    key = f"campaign_{mechanism}"
    state[key] = {"stage": "preparing", "seeds": list(NEW_SEEDS), "runs": {}}
    _write_state(state)

    runs = []
    for seed in NEW_SEEDS:
        run = g.prepare_training(_options(seed, mechanism), MAP_OPTIONS, CAMPAIGN_ROOT,
                                 SELECTION, enabled=True)
        runs.append(run)
        state[key]["runs"][str(seed)] = str(run)
        _write_state(state)

    camp = campaign.create_campaign(runs, enabled=True)
    state[key]["campaign"] = str(camp)
    state[key]["stage"] = "launching"
    _write_state(state)

    campaign.launch_campaign(camp, enabled=True, interpreter=sys.executable)
    state[key]["stage"] = "running"
    _write_state(state)

    start = time.time()
    while True:
        try:
            report = campaign.read_campaign(camp)
        except (OSError, ValueError) as exc:
            report = {"state": f"READ_ERROR: {exc}"}
        cs = report.get("state")
        # read_campaign returns state as a dict ({'state': 'COMPLETE', 'exit_code': 0, ...}),
        # not a bare string; comparing the dict to "COMPLETE" never matched and the poll loop
        # span forever on an already-finished campaign (observed 2026-11-11).
        if isinstance(cs, dict):
            cs = cs.get("state")
        state[key]["campaign_state"] = cs
        state[key]["run_states"] = [
            {"seed": r.get("seed"), "state": r.get("state"), "exit_code": r.get("exit_code")}
            for r in (report.get("runs") or [])
        ]
        _write_state(state)
        if cs in ("COMPLETE", "FAILED"):
            break
        if time.time() - start > TIMEOUT_SECONDS:
            state[key]["campaign_state"] = "TIMEOUT"
            _write_state(state)
            break
        time.sleep(POLL_SECONDS)

    state[key]["stage"] = "done"
    _write_state(state)
    return state[key].get("campaign_state") == "COMPLETE"


def main():
    state = {
        "started_at": old._now(),
        "team": TEAM,
        "new_seeds": list(NEW_SEEDS),
        "mechanisms": list(MECHANISMS),
        "basis": "pre-registration Appendix B.2 (seeds fixed before any result was seen)",
        "supervisor": "resilient_training_campaign (WinError 5/32/33 retry)",
    }
    _write_state(state)

    ok = True
    for mechanism in MECHANISMS:
        ok &= _run_campaign(mechanism, state)
        state["progress"] = f"{mechanism} done"
        _write_state(state)

    state["final_state"] = "ALL_DONE" if ok else "SOME_FAILED"
    state["finished_at"] = old._now()
    _write_state(state)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
