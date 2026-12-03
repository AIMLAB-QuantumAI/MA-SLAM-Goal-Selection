"""Link measurement for the LoCoBot Wi-Fi (docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md).

Runs on one robot's NUC (Linux) against a peer and appends one row per measurement to a CSV. It uses only the standard
library plus the system tools ``iw``, ``ping`` and ``iperf3``; the parsers are pure functions so they can be checked
without hardware (tests/test_measure_link.py). The output formats of the tools were written down from their documented
layout and have **not** been run on the robots yet: check the first row of each kind against the raw tool output.

  python scripts/measure_link.py sample     --iface wlan0 --peer 10.0.0.2 --out link.csv --point P03 --distance-m 10 --walls 1
  python scripts/measure_link.py throughput --peer 10.0.0.2 --out link.csv --point P03 --distance-m 10 --walls 1 [--udp-mbps 20] [--reverse]
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

META_FIELDS = ["time_iso", "kind", "point", "distance_m", "walls", "band_ghz", "topology", "direction", "note"]
SAMPLE_FIELDS = ["rssi_mean_dbm", "rssi_min_dbm", "rssi_max_dbm", "rssi_samples", "tx_bitrate_mbps", "rx_bitrate_mbps",
                 "freq_mhz", "ping_sent", "ping_received", "loss_pct", "rtt_min_ms", "rtt_avg_ms", "rtt_max_ms", "rtt_mdev_ms"]
THROUGHPUT_FIELDS = ["protocol", "udp_target_mbps", "throughput_mbps", "lost_percent", "jitter_ms", "retransmits"]
ALL_FIELDS = META_FIELDS + SAMPLE_FIELDS + THROUGHPUT_FIELDS


def parse_iw_link(text: str) -> Dict[str, Optional[float]]:
    """``iw dev <iface> link``: signal [dBm], bit rates [Mbit/s] and frequency [MHz]; None where a field is absent
    (not associated, or a driver that does not report it)."""
    def num(pattern: str) -> Optional[float]:
        m = re.search(pattern, text)
        return float(m.group(1)) if m else None
    return {"signal_dbm": num(r"signal:\s*(-?\d+(?:\.\d+)?)\s*dBm"),
            "tx_bitrate_mbps": num(r"tx bitrate:\s*(\d+(?:\.\d+)?)\s*MBit/s"),
            "rx_bitrate_mbps": num(r"rx bitrate:\s*(\d+(?:\.\d+)?)\s*MBit/s"),
            "freq_mhz": num(r"freq:\s*(\d+(?:\.\d+)?)")}


def parse_ping(text: str) -> Dict[str, Optional[float]]:
    """iputils ``ping`` summary. Total loss has no rtt line, so the rtt values are None then."""
    out: Dict[str, Optional[float]] = {"sent": None, "received": None, "loss_pct": None,
                                       "rtt_min_ms": None, "rtt_avg_ms": None, "rtt_max_ms": None, "rtt_mdev_ms": None}
    m = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received.*?(\d+(?:\.\d+)?)% packet loss", text)
    if m:
        out["sent"], out["received"], out["loss_pct"] = float(m.group(1)), float(m.group(2)), float(m.group(3))
    m = re.search(r"=\s*(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)\s*ms", text)
    if m:
        out["rtt_min_ms"], out["rtt_avg_ms"], out["rtt_max_ms"], out["rtt_mdev_ms"] = (float(g) for g in m.groups())
    return out


def parse_iperf3(text: str) -> Dict[str, Optional[float]]:
    """``iperf3 -J``. TCP reports the received sum and the retransmits of the sender, UDP the receiver's loss and jitter."""
    end = json.loads(text)["end"]
    if "sum_received" in end:                       # TCP
        return {"throughput_mbps": end["sum_received"]["bits_per_second"] / 1e6, "lost_percent": None, "jitter_ms": None,
                "retransmits": end.get("sum_sent", {}).get("retransmits")}
    s = end["sum"]                                  # UDP
    return {"throughput_mbps": s["bits_per_second"] / 1e6, "lost_percent": s.get("lost_percent"),
            "jitter_ms": s.get("jitter_ms"), "retransmits": None}


def summarize_rssi(values: List[float]) -> Dict[str, Optional[float]]:
    if not values:
        return {"rssi_mean_dbm": None, "rssi_min_dbm": None, "rssi_max_dbm": None, "rssi_samples": 0}
    return {"rssi_mean_dbm": sum(values) / len(values), "rssi_min_dbm": min(values), "rssi_max_dbm": max(values),
            "rssi_samples": len(values)}


def _run(cmd: List[str], timeout: float) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout


def append_row(path: Path, row: Dict[str, object]) -> None:
    unknown = set(row) - set(ALL_FIELDS)
    if unknown:
        raise ValueError(f"unknown columns: {sorted(unknown)}")
    new = not path.exists() or path.stat().st_size == 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=ALL_FIELDS, extrasaction="raise")
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in ALL_FIELDS})


def _meta(args, kind: str) -> Dict[str, object]:
    return {"time_iso": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "kind": kind, "point": args.point, "distance_m": args.distance_m,
            "walls": args.walls, "band_ghz": args.band_ghz, "topology": args.topology,
            "direction": "reverse" if getattr(args, "reverse", False) else "forward", "note": args.note}


def cmd_sample(args) -> int:
    """Ping the peer for ``--seconds`` at ``--interval`` while sampling ``iw link`` once per second."""
    count = max(1, int(args.seconds / args.interval))
    ping = subprocess.Popen(["ping", "-c", str(count), "-i", str(args.interval), "-s", str(args.payload), args.peer],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    rssi: List[float] = []
    last: Dict[str, Optional[float]] = {}
    t_end = time.time() + args.seconds + 5
    while ping.poll() is None and time.time() < t_end:
        last = parse_iw_link(_run(["iw", "dev", args.iface, "link"], timeout=5))
        if last["signal_dbm"] is not None:
            rssi.append(last["signal_dbm"])
        time.sleep(1.0)
    out, _ = ping.communicate(timeout=30)
    p = parse_ping(out)
    row = _meta(args, "sample")
    row.update(summarize_rssi(rssi))
    row.update(tx_bitrate_mbps=last.get("tx_bitrate_mbps"), rx_bitrate_mbps=last.get("rx_bitrate_mbps"),
               freq_mhz=last.get("freq_mhz"), ping_sent=p["sent"], ping_received=p["received"], loss_pct=p["loss_pct"],
               rtt_min_ms=p["rtt_min_ms"], rtt_avg_ms=p["rtt_avg_ms"], rtt_max_ms=p["rtt_max_ms"], rtt_mdev_ms=p["rtt_mdev_ms"])
    append_row(Path(args.out), row)
    print({k: row[k] for k in ("rssi_mean_dbm", "loss_pct", "rtt_avg_ms")})
    return 0


def cmd_throughput(args) -> int:
    cmd = ["iperf3", "-c", args.peer, "-J", "-t", str(args.seconds)]
    if args.udp_mbps:
        cmd += ["-u", "-b", f"{args.udp_mbps}M"]
    if args.reverse:
        cmd.append("-R")
    r = parse_iperf3(_run(cmd, timeout=args.seconds + 30))
    row = _meta(args, "throughput")
    row.update(protocol="udp" if args.udp_mbps else "tcp", udp_target_mbps=args.udp_mbps or "",
               throughput_mbps=r["throughput_mbps"], lost_percent=r["lost_percent"], jitter_ms=r["jitter_ms"],
               retransmits=r["retransmits"])
    append_row(Path(args.out), row)
    print({k: row[k] for k in ("protocol", "throughput_mbps", "lost_percent")})
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("sample", "throughput"):
        p = sub.add_parser(name)
        p.add_argument("--peer", required=True)
        p.add_argument("--out", required=True, help="CSV to append to")
        p.add_argument("--point", required=True, help="measurement point id from the protocol (e.g. P03)")
        p.add_argument("--distance-m", type=float, required=True, help="measured with a laser meter or floor marks")
        p.add_argument("--walls", type=int, default=0, help="walls or closed doors between the two robots")
        p.add_argument("--band-ghz", type=float, default=5.0)
        p.add_argument("--topology", default="infrastructure", help="infrastructure | adhoc | mesh")
        p.add_argument("--note", default="")
    s = sub.choices["sample"]
    s.add_argument("--iface", default="wlan0")
    s.add_argument("--seconds", type=float, default=60.0)
    s.add_argument("--interval", type=float, default=0.2, help="ping interval; below 0.2 s needs root")
    s.add_argument("--payload", type=int, default=56, help="ping payload bytes")
    s.set_defaults(func=cmd_sample)
    t = sub.choices["throughput"]
    t.add_argument("--seconds", type=int, default=10)
    t.add_argument("--udp-mbps", type=float, default=0.0, help="0 = TCP")
    t.add_argument("--reverse", action="store_true", help="peer sends (measures the other direction)")
    t.set_defaults(func=cmd_throughput)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
