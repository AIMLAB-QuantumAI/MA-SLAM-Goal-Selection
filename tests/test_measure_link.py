"""scripts/measure_link.py: the parsers on sample tool output, the CSV writer, and the argument layout.

The sample texts follow the documented layout of ``iw``, iputils ``ping`` and ``iperf3 -J``; they are not captures from the
robots, so a first run on the NUC must still be compared with the raw output.
"""
import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = "measure_link_under_test"
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "measure_link.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ml = _load()

IW = """Connected to 04:d4:c4:12:34:56 (on wlan0)
\tSSID: lab
\tfreq: 5180
\tRX: 1234567 bytes (9876 packets)
\tTX: 7654321 bytes (5432 packets)
\tsignal: -52 dBm
\trx bitrate: 433.3 MBit/s VHT-MCS 4 80MHz short GI VHT-NSS 2
\ttx bitrate: 390.0 MBit/s VHT-MCS 4 80MHz VHT-NSS 2
"""

PING = """PING 10.0.0.2 (10.0.0.2) 56(84) bytes of data.
--- 10.0.0.2 ping statistics ---
100 packets transmitted, 97 received, 3% packet loss, time 19810ms
rtt min/avg/max/mdev = 1.880/5.321/45.100/6.011 ms
"""


def test_parse_iw_link():
    r = ml.parse_iw_link(IW)
    assert r == {"signal_dbm": -52.0, "tx_bitrate_mbps": 390.0, "rx_bitrate_mbps": 433.3, "freq_mhz": 5180.0}
    assert all(v is None for v in ml.parse_iw_link("Not connected.\n").values())


def test_parse_ping_with_loss_and_total_loss():
    r = ml.parse_ping(PING)
    assert (r["sent"], r["received"], r["loss_pct"]) == (100.0, 97.0, 3.0)
    assert (r["rtt_min_ms"], r["rtt_avg_ms"], r["rtt_max_ms"], r["rtt_mdev_ms"]) == (1.88, 5.321, 45.1, 6.011)
    dead = ml.parse_ping("--- 10.0.0.2 ping statistics ---\n50 packets transmitted, 0 received, 100% packet loss, time 10003ms\n")
    assert dead["loss_pct"] == 100.0 and dead["rtt_avg_ms"] is None
    errors = ml.parse_ping("--- x ping statistics ---\n10 packets transmitted, 8 received, +2 errors, 20% packet loss, time 1ms\n")
    assert errors["loss_pct"] == 20.0 and errors["received"] == 8.0


def test_parse_iperf3_tcp_and_udp():
    tcp = json.dumps({"end": {"sum_sent": {"bits_per_second": 90e6, "retransmits": 12},
                              "sum_received": {"bits_per_second": 88e6}}})
    r = ml.parse_iperf3(tcp)
    assert r["throughput_mbps"] == pytest.approx(88.0) and r["retransmits"] == 12 and r["lost_percent"] is None
    udp = json.dumps({"end": {"sum": {"bits_per_second": 19.2e6, "jitter_ms": 0.8, "lost_packets": 40, "packets": 1000,
                                       "lost_percent": 4.0}}})
    r = ml.parse_iperf3(udp)
    assert r["throughput_mbps"] == pytest.approx(19.2) and r["lost_percent"] == 4.0 and r["jitter_ms"] == 0.8


def test_summarize_rssi():
    assert ml.summarize_rssi([])["rssi_samples"] == 0
    s = ml.summarize_rssi([-50.0, -60.0, -55.0])
    assert (s["rssi_mean_dbm"], s["rssi_min_dbm"], s["rssi_max_dbm"], s["rssi_samples"]) == (-55.0, -60.0, -50.0, 3)


def test_append_row_writes_header_once_and_rejects_unknown_columns(tmp_path):
    path = tmp_path / "sub" / "link.csv"
    ml.append_row(path, {"kind": "sample", "point": "P01", "loss_pct": 3.0})
    ml.append_row(path, {"kind": "throughput", "point": "P01", "throughput_mbps": 88.0})
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert [r["kind"] for r in rows] == ["sample", "throughput"] and rows[0]["loss_pct"] == "3.0"
    assert rows[1]["loss_pct"] == "" and path.read_text(encoding="utf-8").count("time_iso") == 1
    with pytest.raises(ValueError):
        ml.append_row(path, {"not_a_column": 1})


def test_argument_layout():
    with pytest.raises(SystemExit):
        ml.main(["sample", "--peer", "10.0.0.2"])          # --out, --point, --distance-m are required
