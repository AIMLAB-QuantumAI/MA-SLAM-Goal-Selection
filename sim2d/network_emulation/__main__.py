"""CLI for the socket-level network emulator.

    python -m sim2d.network_emulation schema
    python -m sim2d.network_emulation demo --out results/network_emulation
    python -m sim2d.network_emulation compare --condition lossy --out results/network_emulation

``demo`` runs the whole conditions sweep on a 3-node chain (A-B-C, B the relay) and writes one report
directory per condition plus a ``summary.md``. Every report states that it is an emulation.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from .compare import VALIDITY_LIMITS, build_report
from .profile import NetworkProfile, json_schema
from .replay import replay_trace
from .trace import map_delta_trace

#: The four conditions the report is built to separate. Bandwidths are low on purpose: a frame must take
#: long enough to serialize that the shaping dominates the loopback floor.
CONDITIONS: Dict[str, Dict[str, float]] = {
    "no_impairment": {"bandwidth_bps": 4.0e6, "propagation_delay_s": 0.0, "loss_probability": 0.0},
    "bandwidth_limited": {"bandwidth_bps": 2.0e4, "propagation_delay_s": 0.0, "loss_probability": 0.0},
    "delayed": {"bandwidth_bps": 4.0e6, "propagation_delay_s": 0.05, "loss_probability": 0.0},
    "lossy": {"bandwidth_bps": 4.0e6, "propagation_delay_s": 0.0, "loss_probability": 0.5},
}


def _profile(condition: str, *, seed: int = 7, node_count: int = 3, horizon_s: float = 10.0,
             forward: bool = True) -> NetworkProfile:
    settings = CONDITIONS[condition]
    forward_flags = [True] * node_count
    if not forward:
        forward_flags[1] = False
    return NetworkProfile.chain(
        node_count=node_count, profile_id=f"chain{node_count}_{condition}" + ("" if forward else "_noforward"),
        bandwidth_bps=settings["bandwidth_bps"], propagation_delay_s=settings["propagation_delay_s"],
        loss_probability=settings["loss_probability"], seed=seed, horizon_s=horizon_s,
        forward_enabled=forward_flags, ack_timeout_s=3.0, max_retries=1,
        description=f"3-node chain A-B-C, B relays; condition={condition}; EMULATED, not measured")


def _run_condition(condition: str, out_root: Optional[Path], *, seed: int, messages: int,
                   cells: int, forward: bool) -> Dict[str, object]:
    profile = _profile(condition, seed=seed, forward=forward)
    trace = map_delta_trace(cells_per_message=cells, count=messages, origin=0, receiver=2,
                            trace_id=f"map_delta_{messages}x{cells}")
    socket_run = replay_trace(trace, profile)
    report = build_report(trace, profile, socket_run, label=f"{condition}{'' if forward else '_noforward'}")
    written: Dict[str, Path] = {}
    if out_root is not None:
        written = report.write(out_root / report.label)
    summary = {
        "condition": report.label,
        "delivered_in_horizon_socket": len(socket_run.delivered_in_horizon),
        "delivered_in_horizon_sim": report.sim_run.delivered_in_horizon,
        "bytes_attempted_socket": socket_run.bytes_attempted,
        "bytes_attempted_sim": report.sim_run.metrics["bytes_attempted"],
        "latency_mean_socket_s": report.socket_run.latency_summary()["mean"],
        "latency_mean_sim_ticks": report.sim_run.metrics["end_to_end_latency_ticks"],
        "drops_socket": dict(socket_run.drop_reasons),
        "drops_sim": dict(report.sim_run.metrics["drop_reasons"]),
        "loopback_floor_s": socket_run.loopback_floor_s,
        "report_dir": str(written.get("report_json", "")),
    }
    return summary


def cmd_schema(args: argparse.Namespace) -> int:
    print(json.dumps(json_schema(), indent=2))
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    out_root = Path(args.out) / time.strftime("%Y%m%d_%H%M%S") if args.out else None
    rows: List[Dict[str, object]] = []
    for condition in (args.conditions or list(CONDITIONS)):
        rows.append(_run_condition(condition, out_root, seed=args.seed, messages=args.messages,
                                   cells=args.cells, forward=True))
        print(f"[{condition}] delivered socket={rows[-1]['delivered_in_horizon_socket']} "
              f"sim={rows[-1]['delivered_in_horizon_sim']} drops={rows[-1]['drops_socket']}")
    rows.append(_run_condition("no_impairment", out_root, seed=args.seed, messages=args.messages,
                               cells=args.cells, forward=False))
    print(f"[no_impairment_noforward] delivered socket={rows[-1]['delivered_in_horizon_socket']} "
          f"drops={rows[-1]['drops_socket']}")
    if out_root is not None:
        lines = ["# Socket emulation conditions sweep", "",
                 "3-node chain A-B-C with B as the relay. EMULATED on loopback sockets; not a measured radio link.",
                 "", "| condition | delivered (socket) | delivered (sim) | bytes attempted (socket/sim) | "
                 "drops (socket) |", "|---|---|---|---|---|"]
        for row in rows:
            lines.append(f"| {row['condition']} | {row['delivered_in_horizon_socket']} | "
                         f"{row['delivered_in_horizon_sim']} | {row['bytes_attempted_socket']}/"
                         f"{row['bytes_attempted_sim']} | {row['drops_socket']} |")
        lines += ["", "## Validity limits", ""] + [f"- {item}" for item in VALIDITY_LIMITS] + [""]
        (out_root / "summary.md").write_text("\n".join(lines), encoding="utf-8")
        (out_root / "summary.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {out_root}")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    out_root = Path(args.out) / time.strftime("%Y%m%d_%H%M%S") if args.out else None
    row = _run_condition(args.condition, out_root, seed=args.seed, messages=args.messages,
                         cells=args.cells, forward=not args.no_forward)
    print(json.dumps(row, indent=2))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sim2d.network_emulation", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("schema", help="print the network-profile/1 JSON Schema").set_defaults(func=cmd_schema)

    for name, help_text in (("demo", "run every condition and write reports"),
                            ("compare", "run one condition and write one report")):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--out", default=None, help="directory to write report folders into")
        p.add_argument("--seed", type=int, default=7)
        p.add_argument("--messages", type=int, default=4, help="messages in the trace")
        p.add_argument("--cells", type=int, default=8, help="map cells per message")
    demo = sub.choices["demo"]
    demo.add_argument("--conditions", nargs="*", choices=sorted(CONDITIONS), default=None)
    demo.set_defaults(func=cmd_demo)
    compare = sub.choices["compare"]
    compare.add_argument("--condition", choices=sorted(CONDITIONS), default="no_impairment")
    compare.add_argument("--no-forward", action="store_true", help="disable the relay's forwarding")
    compare.set_defaults(func=cmd_compare)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
