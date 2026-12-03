"""RELAY-assignment diversity pre-check (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md section 3, P4).

``GreedyCDSPolicy`` is deterministic given ``comm_state``/``statuses``: on ``comm_preset="ideal"`` (a complete graph,
no faults) it picks the same single highest-degree robot every episode, since domination needs nothing more.
``comm_preset="mesh"`` (a distance-limited graph) is the minimum needed for the relay set to depend on which robots
happen to be near each other -- but nothing before this script measured whether it actually does, across episodes and
robots, at the scale (N=4, 50x30 map) Stage 1a/1b's ablation runs at.

Protocol: for ``--episodes`` episodes (seeds ``--seed .. --seed+episodes-1``), reset a ``MultiAgentExplorationEnv``
with the given ``--comm-range`` (mesh) and ``GreedyCDSPolicy``, then run ``--steps`` decisions of uniformly random
*valid* actions (sampled from ``info["action_mask"]`` with a private generator, so the environment's own random
stream is untouched and a run is reproducible from ``--seed``) and record ``info["agent_role"]`` every step. No
training happens -- this is a few seconds of environment stepping, not a training run.

Reported: which robot(s) were ever RELAY in each episode, how many distinct robots were ever RELAY across all
episodes, and how many distinct RELAY *sets* occurred (an unchanging single robot across every episode -- the
degenerate ``comm_preset="ideal"`` case -- means only 1 in each of those columns).

    python scripts/check_relay_assignment.py --comm-range 30.0 --episodes 10 --steps 40
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from env import MultiAgentExplorationEnv  # noqa: E402
from sim2d.comm import CommConfig  # noqa: E402
from sim2d.relay_policy import AgentRole, GreedyCDSPolicy  # noqa: E402


def _sample_valid_actions(mask: np.ndarray, rng: np.random.Generator) -> List[int]:
    """One uniformly random valid flat action index per agent row of ``mask`` (bool[N, cells])."""
    return [int(rng.choice(np.flatnonzero(row))) for row in mask]


def run_episode(num_agents: int, comm_range: float, steps: int, seed: int) -> Dict[str, Any]:
    env = MultiAgentExplorationEnv(
        num_agents=num_agents,
        comm_config=CommConfig(enabled=True, comm_range=comm_range),
        relay_policy=GreedyCDSPolicy(),
        target_coverage=2.0,  # never let the episode terminate early on coverage; this is about role assignment
    )
    _, info = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    ever_relay = np.zeros(num_agents, dtype=bool)
    role_snapshots: List[List[int]] = []
    for _ in range(steps):
        w = env.action_width
        flat = _sample_valid_actions(info["action_mask"], rng)
        actions = [(f % w, f // w) for f in flat]
        _, _, terminated, truncated, info = env.step(actions)
        role = info.get("agent_role")
        if role is not None:
            ever_relay |= role == AgentRole.RELAY
            role_snapshots.append(role.tolist())
        if terminated or truncated:
            break
    return {
        "seed": seed,
        "ever_relay": np.flatnonzero(ever_relay).tolist(),
        "role_snapshots": role_snapshots,
    }


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--num-agents", type=int, default=4)
    parser.add_argument("--comm-range", type=float, default=30.0, help="mesh comm_range [cells]; 50x30 map diagonal is ~58.3")
    parser.add_argument("--episodes", type=int, default=10)
    parser.add_argument("--steps", type=int, default=40, help="decisions per episode (30-50 recommended)")
    parser.add_argument("--seed", type=int, default=0, help="first episode's seed; episode i uses seed+i")
    parser.add_argument("--json", type=str, default=None, help="also write the full per-episode report here")
    args = parser.parse_args(argv)

    episodes = [
        run_episode(args.num_agents, args.comm_range, args.steps, args.seed + i)
        for i in range(args.episodes)
    ]

    distinct_robots = sorted({r for ep in episodes for r in ep["ever_relay"]})
    distinct_sets = sorted({tuple(ep["ever_relay"]) for ep in episodes})

    print(f"num_agents={args.num_agents} comm_range={args.comm_range} episodes={args.episodes} steps={args.steps}")
    for ep in episodes:
        print(f"  seed {ep['seed']:>4}: ever-RELAY = {ep['ever_relay']}")
    print(f"distinct robots ever RELAY (of {args.num_agents}): {distinct_robots}")
    print(f"distinct RELAY sets across episodes: {len(distinct_sets)} -> {distinct_sets}")
    if len(distinct_sets) <= 1:
        print("DEGENERATE: every episode assigned the exact same RELAY set -- comm_range/topology does not vary "
              "the assignment at this scale. Raising comm_range or using a less symmetric spawn is needed before "
              "Stage 1b can observe anything but a fixed robot always being the relay.")
    else:
        print("OK: the RELAY set varies across episodes.")

    if args.json:
        Path(args.json).write_text(json.dumps({
            "num_agents": args.num_agents, "comm_range": args.comm_range, "episodes": episodes,
            "distinct_robots": distinct_robots, "distinct_sets": [list(s) for s in distinct_sets],
        }, indent=2))
        print(f"wrote {args.json}")


if __name__ == "__main__":
    main()
