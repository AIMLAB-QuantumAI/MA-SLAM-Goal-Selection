"""Paired radio-only contrast: one snapshot, two runs, ``forward_enabled`` the only difference.

Why this script exists
----------------------
The ACTUATOR_FAILED / SHUTDOWN pair cannot answer "what does relaying buy us?", because moving from one to the other
changes a robot's location, its sensing and its stored data at the same time as its radio. This harness varies the
radio alone:

  1. **snapshot** -- build one episode state and freeze it: the map, the spawn, every robot's position, every robot's
     own-sensed payload (the cells it discovered itself, which is what travels), the fault target and the decision it
     failed at. Written out so both arms demonstrably start from the same bytes.
  2. **two arms** -- restore that snapshot twice under ``delivery_mode="transport"``. In both arms the target robot is
     ACTUATOR_FAILED and pinned to ``can_move=False``, ``can_sense=False`` (its stored content stays exactly what the
     snapshot froze) and the same ``can_export_storage``. The single difference is ``forward_enabled``: with it on the
     robot relays third-party messages, with it off it still sends and receives its own but carries nothing through.
  3. **measure** -- per exchange round, the cells each robot's belief holds that it did not sense itself
     (received unique payload, in cells and in transport bytes) and ``T_union95``: the first round at which the fleet's
     total belief entries reach 95 % of what the forwarding arm ends up holding. The off arm reporting ``None`` is the
     result, not a failure: the knowledge never gets there.

Nothing moves or senses during the two arms, so motion and sensing cannot leak into the contrast -- they are identical
by construction, restored from the same snapshot.

    python scripts/radio_relay_contrast.py                         # the default 5-robot chain smoke scenario
    python scripts/radio_relay_contrast.py --rounds 12 --json out.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from sim2d.comm import CommConfig  # noqa: E402
from sim2d.component_maps import ComponentMapEnv  # noqa: E402
from sim2d.presets import reward_preset  # noqa: E402

UNKNOWN = 0
ENV_KW = dict(obs_mode="local", local_window=33, neighbor_obs="knn", knn_k=8, aux_obs=True)
# a line of robots each in range of its neighbours only: the middle one is the only path between the two halves
DEFAULT_LINE = ((3, 3), (8, 3), (13, 3), (18, 3), (23, 3))
DEFAULT_TARGET = 2


def build_env(num_agents: int, comm_range: float, seed: int) -> ComponentMapEnv:
    env = ComponentMapEnv(num_agents=num_agents, reward_config=reward_preset("v2"), target_coverage=2.0,
                          comm_config=CommConfig(enabled=True, comm_range=comm_range),
                          delivery_mode="transport", **ENV_KW)
    env.reset(seed=seed)
    return env


def take_snapshot(positions: Tuple[Tuple[int, int], ...], comm_range: float, seed: int,
                  target: int, fault_step: int) -> Dict[str, Any]:
    """One frozen episode state: positions, per-robot own-sensed payload, fault target and time."""
    env = build_env(len(positions), comm_range, seed)
    env.agent_positions[:] = np.asarray(positions, dtype=np.int32)
    env.global_map.fill(UNKNOWN)
    env._belief_ready = False
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)   # rebuilds beliefs and the own logs
    return {
        "seed": seed,
        "comm_range": comm_range,
        "positions": [[int(x), int(y)] for x, y in np.asarray(env.agent_positions)],
        "own_log": [[list(map(int, cell)) for cell in log] for log in env._own_log],
        "fault_target": int(target),
        "fault_step": int(fault_step),
        "map_shape": [int(env.map_height), int(env.map_width)],
    }


def restore(snapshot: Dict[str, Any], forward_enabled: bool, export_storage: bool) -> ComponentMapEnv:
    """A fresh env carrying exactly the snapshot, with the target's capabilities pinned for this arm."""
    positions = np.asarray(snapshot["positions"], dtype=np.int32)
    env = build_env(len(positions), float(snapshot["comm_range"]), int(snapshot["seed"]))
    env.agent_positions[:] = positions
    env.beliefs.fill(UNKNOWN)
    env.known_failed.fill(False)
    env._own_log = [[tuple(int(v) for v in cell) for cell in log] for log in snapshot["own_log"]]
    for i, log in enumerate(env._own_log):
        for x, y, value in log:
            env.beliefs[i, y, x] = value
    env._belief_ig.fill(0)                       # force the gain caches to be rebuilt from the restored beliefs
    env._belief_ig_src.fill(UNKNOWN)
    env._sent_upto[:] = 0
    env._transport = None
    env._transport_clock = 0.0
    env._msg_seq = 0
    env._prev_live = []
    env._prev_status = np.zeros(env.num_agents, dtype=np.int8)
    env._belief_ready = True
    env._rebuild_alive_union(env._status_array())
    env._derived = None
    target = int(snapshot["fault_target"])
    env.inject_fault(target, "actuator")         # the fault itself is identical in both arms
    env.set_capability_override(target, can_move=False, can_sense=False,
                               can_export_storage=export_storage, forward_enabled=forward_enabled)
    return env


def own_entries(env: ComponentMapEnv) -> np.ndarray:
    """``int[N]`` cells each robot sensed itself (the payload it owns and never has to receive)."""
    return np.array([len({(x, y) for x, y, _ in log}) for log in env._own_log], dtype=np.int64)


def run_arm(snapshot: Dict[str, Any], forward_enabled: bool, export_storage: bool, rounds: int) -> Dict[str, Any]:
    env = restore(snapshot, forward_enabled, export_storage)
    own = own_entries(env)
    trace: List[Dict[str, Any]] = []
    info: Dict[str, Any] = {}
    for _ in range(rounds):
        env._derived = None
        info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
        held = (env.beliefs != UNKNOWN).sum(axis=(1, 2))
        trace.append({
            "entries_total": int(held.sum()),
            "received_cells": int((held - own).clip(min=0).sum()),
            "received_cells_per_robot": [int(v) for v in (held - own).clip(min=0)],
            "bytes_delivered_unique": int(info["transport"]["bytes_delivered_unique"]),
            "drops_forwarding_disabled": int(info["transport"]["drop_reasons"].get("forwarding_disabled", 0)),
            "num_components": int(info["num_components"]),
        })
    return {
        "forward_enabled": bool(forward_enabled),
        "can_export_storage": bool(export_storage),
        "own_cells_per_robot": [int(v) for v in own],
        "trace": trace,
        "final": trace[-1] if trace else {},
        "coverage": float(info.get("coverage", 0.0)),
        "coverage_largest": float(info.get("coverage_largest", 0.0)),
    }


def t_union95(trace: List[Dict[str, Any]], reference_total: int) -> Optional[int]:
    """First 1-based round whose total belief entries reach 95 % of ``reference_total``; ``None`` if never."""
    threshold = 0.95 * float(reference_total)
    for i, row in enumerate(trace, start=1):
        if float(row["entries_total"]) >= threshold:
            return i
    return None


def contrast(snapshot: Dict[str, Any], rounds: int, export_storage: bool) -> Dict[str, Any]:
    on = run_arm(snapshot, True, export_storage, rounds)
    off = run_arm(snapshot, False, export_storage, rounds)
    reference = int(on["trace"][-1]["entries_total"]) if on["trace"] else 0
    on["t_union95"] = t_union95(on["trace"], reference)
    off["t_union95"] = t_union95(off["trace"], reference)
    return {
        "snapshot": {k: v for k, v in snapshot.items() if k != "own_log"},
        "own_cells_identical": on["own_cells_per_robot"] == off["own_cells_per_robot"],
        "rounds": rounds,
        "forwarding_on": on,
        "forwarding_off": off,
        "delta": {
            "received_cells": int(on["final"]["received_cells"] - off["final"]["received_cells"]),
            "bytes_delivered_unique": int(on["final"]["bytes_delivered_unique"]
                                          - off["final"]["bytes_delivered_unique"]),
            "t_union95_on": on["t_union95"],
            "t_union95_off": off["t_union95"],
        },
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--comm-range", type=float, default=6.0)
    p.add_argument("--rounds", type=int, default=8, help="exchange rounds per arm")
    p.add_argument("--target", type=int, default=DEFAULT_TARGET, help="the robot whose radio is varied")
    p.add_argument("--fault-step", type=int, default=0, help="recorded in the snapshot; the fault is applied in both arms")
    p.add_argument("--no-export-storage", action="store_true",
                   help="pin can_export_storage=False in BOTH arms (still held identical across them)")
    p.add_argument("--json", type=Path, default=None, help="write the full result here")
    return p


def main(argv: Optional[List[str]] = None) -> None:
    args = build_parser().parse_args(argv)
    snapshot = take_snapshot(DEFAULT_LINE, args.comm_range, args.seed, args.target, args.fault_step)
    result = contrast(snapshot, args.rounds, not args.no_export_storage)
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")

    on, off, delta = result["forwarding_on"], result["forwarding_off"], result["delta"]
    print(f"snapshot: {len(snapshot['positions'])} robots at {snapshot['positions']}, "
          f"comm_range {snapshot['comm_range']}, target robot {snapshot['fault_target']} "
          f"(ACTUATOR_FAILED at step {snapshot['fault_step']}, can_move=False, can_sense=False, "
          f"can_export_storage={on['can_export_storage']})")
    print(f"own-sensed cells per robot (identical in both arms: {result['own_cells_identical']}): "
          f"{on['own_cells_per_robot']}")
    print(f"{'arm':>16} {'received cells':>15} {'unique bytes':>13} {'relay drops':>12} {'T_union95':>10}")
    for name, arm in (("forwarding ON", on), ("forwarding OFF", off)):
        print(f"{name:>16} {arm['final']['received_cells']:>15} {arm['final']['bytes_delivered_unique']:>13} "
              f"{arm['final']['drops_forwarding_disabled']:>12} {str(arm['t_union95']):>10}")
    print(f"{'delta (ON-OFF)':>16} {delta['received_cells']:>15} {delta['bytes_delivered_unique']:>13}")
    print(f"per-robot received cells ON : {on['final']['received_cells_per_robot']}")
    print(f"per-robot received cells OFF: {off['final']['received_cells_per_robot']}")
    if args.json is not None:
        print(f"written: {args.json}")


if __name__ == "__main__":
    main()
