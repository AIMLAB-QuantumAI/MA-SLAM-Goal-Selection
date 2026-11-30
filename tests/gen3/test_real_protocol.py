"""실제 통신 스택 검증 하니스 시험: 궤적 읽기, 지표, 시뮬레이터 단독 비교기, 선택적 실제 스택 재생 스모크."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
RP = ROOT / "scripts" / "gen3" / "real_protocol"
sys.path.insert(0, str(RP))

from lib_real_conditions import condition_link, rows_to_messages  # noqa: E402
from lib_real_metrics import summarize  # noqa: E402
from lib_real_trace import busiest_source, load_trace  # noqa: E402
from exp_real_sim_compare import simulate_trace  # noqa: E402
import exp_real_trace_export as ex  # noqa: E402
from sim2d.comm import Message, MessageKind  # noqa: E402
from sim2d_gen3.transport import encode_compact  # noqa: E402


def make_rows(n=60, spacing=1.0, cells=4):
    rows = []
    for i in range(n):
        payload = [[(i + j) % 90, j, [-1, 0, 1, 2][j % 4]] for j in range(cells)]
        msg = Message(MessageKind.MAP_DELTA, 0, 0, 1, i + 1, i * spacing, payload)
        rows.append({"i": i, "t_s": i * spacing, "src": i % 3, "dst": 1, "bytes": len(encode_compact(msg)),
                     "key": [0, 1, 1, i + 1, 1], "payload": payload})
    return rows


def write_trace(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps({"header": {"map_id": "m", "seed": 0, "profile": "rate1e4", "protocol": "e2e_message_arq",
                                       "encoding": "compact", "n_messages": len(rows)}}) + "\n")
        for r in rows:
            f.write(json.dumps(r) + "\n")


def test_load_trace_sorts_and_filters_by_busiest_source(tmp_path):
    rows = make_rows(9)
    rows[0]["src"] = 1
    rows.reverse()
    p = tmp_path / "t.jsonl"
    write_trace(p, rows)
    _, all_rows = load_trace(p)
    assert [r["t_s"] for r in all_rows] == sorted(r["t_s"] for r in all_rows)
    assert busiest_source(all_rows) == 1 and len(all_rows) == 9
    header, one = load_trace(p, src=-1)
    assert header["src_filter"] == 1 and {r["src"] for r in one} == {1}


def test_summarize_counts_only_deliveries_before_the_deadline():
    rows = make_rows(4)
    out = summarize(rows, {0: 1.0, 1: 2.0, 2: 99.0}, 1000, t_obs=10.0)
    assert out["n_delivered"] == 2 and out["delivery_ratio"] == 0.5
    assert out["latency_mean_s"] == pytest.approx(((1.0 - 0) + (2.0 - 1.0)) / 2)
    assert out["wire_to_app_ratio"] == pytest.approx(1000 / sum(r["bytes"] for r in rows))


def test_condition_links_follow_the_profiles():
    _, _, p, ov = condition_link("rate1e4")
    assert p.rate_bps == 1e4 and p.loss == 0.0 and ov == {"ack_timeout_s": 10.0}
    _, _, p, ov = condition_link("loss30")
    assert p.rate_bps == 1e6 and p.loss == 0.3 and ov == {"ack_timeout_s": 10.0}
    _, st, p, ov = condition_link("nominal")
    assert p.rate_bps == st.rate_bps[0, 1] > 0 and p.loss is None and ov == {}
    assert p.mac_efficiency == 0.55 and 0 < p.per_ref < 0.01


def test_rows_to_messages_send_everything_from_node_0_to_node_1():
    rows = make_rows(5)
    msgs = rows_to_messages(rows)
    assert {(m.sender, m.origin, m.receiver) for m in msgs} == {(0, 0, 1)}
    assert [len(encode_compact(m)) for m in msgs] == [r["bytes"] for r in rows]


def test_sim_compare_lossless_link_delivers_everything_at_serialization_speed():
    rows = make_rows(40, spacing=2.0)
    out = simulate_trace(rows, "nominal", "unreliable", seed=0, drain_s=5.0)
    assert out["delivery_ratio"] == 1.0 and out["encoded_size_matches_trace"]
    _, _, params, _ = condition_link("nominal")
    expect = 8 * rows[0]["bytes"] / (params.rate_bps * params.mac_efficiency)
    assert out["latency_mean_s"] == pytest.approx(expect, rel=0.05)


def test_sim_compare_rate_limited_link_queues_in_order():
    rows = make_rows(10, spacing=0.0)               # 같은 시각 10개: 직렬화 시간의 누적
    out = simulate_trace(rows, "rate1e4", "unreliable", seed=0, drain_s=600.0)
    total = 8 * sum(r["bytes"] for r in rows) / 1e4
    assert out["delivery_ratio"] == 1.0
    assert out["latency_p95_s"] <= total + 1e-6 and out["latency_p95_s"] > 0.8 * total


def test_sim_compare_loss30_arq_recovers_what_unreliable_loses():
    rows = make_rows(300, spacing=0.5)
    lost = simulate_trace(rows, "loss30", "unreliable", seed=1, drain_s=120.0)
    arq = simulate_trace(rows, "loss30", "e2e_message_arq", seed=1, drain_s=120.0)
    assert 0.6 < lost["delivery_ratio"] < 0.8
    assert arq["delivery_ratio"] > 0.97 and arq["wire_to_app_ratio"] > lost["wire_to_app_ratio"]


def _venv_python():
    p = os.environ.get("MA_SLAM_REAL_VENV_PYTHON", r"C:\AIMLAB\.tmp-overnight\handoff\real\venv\Scripts\python.exe")
    return p if Path(p).exists() else None


@pytest.mark.skipif(_venv_python() is None, reason="real-stack virtualenv (aioquic, paho, amqtt, cyclonedds) not present")
@pytest.mark.parametrize("script,extra", [("exp_real_replay_quic.py", []), ("exp_real_replay_tcp.py", []),
                                          ("exp_real_replay_mqtt.py", ["--qos", "1"])])
def test_real_stack_smoke_replay_delivers_on_the_nominal_link(tmp_path, script, extra):
    rows = make_rows(40, spacing=0.5)
    trace = tmp_path / "t.jsonl"
    write_trace(trace, rows)
    from lib_real_conditions import condition_link as cl
    from dataclasses import asdict
    _, _, params, _ = cl("nominal")
    links = tmp_path / "links.json"
    links.write_text(json.dumps({"nominal": {"params": asdict(params)}}))
    out = tmp_path / "out.json"
    cmd = [_venv_python(), str(RP / script), "--trace", str(trace), "--condition", "nominal", "--link-json", str(links),
           "--seeds", "0", "--time-scale", "2", "--drain-s", "5", "--out", str(out)] + extra
    if script.endswith("quic.py"):
        cmd += ["--cert-dir", str(tmp_path / "cert")]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    result = json.loads(out.read_text())[0]
    assert result["delivery_ratio"] == 1.0 and result["latency_mean_s"] < 2.0


def test_trace_export_records_messages_and_restores_the_transport(tmp_path):

    from sim2d_gen3.transport import RealisticTransport
    enqueue, arrive = RealisticTransport.enqueue, RealisticTransport._arrive
    assert ex.main(["--out-dir", str(tmp_path), "--maps", "1", "--horizon", "6", "--agents", "8"]) == 0
    assert RealisticTransport.enqueue is enqueue and RealisticTransport._arrive is arrive
    (path,) = list(tmp_path.glob("trace_*.jsonl"))
    header, rows = load_trace(path)
    assert header["n_messages"] == len(rows) > 0 and header["profile"] == "rate1e4" and header["encoding"] == "compact"
    assert all(r["src"] != r["dst"] and r["bytes"] > 0 and r["payload"] for r in rows)
    assert all((r["sim_latency_s"] is not None) == r["sim_delivered"] for r in rows)
