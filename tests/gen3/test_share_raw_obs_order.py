"""[Gen.3.7] 원시 관측 기록(S-OBS, 명세 4.2절)의 갱신 시점과 가드(감사 A-I2 M2).

원시 관측 기록은 열기(t = 0)와 매 닫기에서 발행(``_gen3_enqueue``)보다 먼저 갱신되어야 S-OBS 정책이 t = 0 초기 센싱을 첫 발행에
쓴다. 원시 관측을 자료원으로 고른 설정은 ``Gen3Env(raw_obs=True)`` 없이 만들 수 없고, 평가 하니스는 그 설정에서 기록을 켠다.
"""
import importlib.util
from pathlib import Path

import pytest

from sim2d_gen3.baselines import FrontierBaseline
from sim2d_gen3.env import Gen3Env
from sim2d_gen3.share import requires_raw_obs
from sim2d_gen3.transport import ProtocolConfig

ROOT = Path(__file__).resolve().parents[2]
SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)
RAW = [("marble_diff", {"source": "raw", "diff_s": 10.0}), ("mocha_pull", {"source": "raw"}),
       ("shi_ogm_sync", {"source": "raw_log"})]
OWN = [("marble_diff", {"source": "own"}), ("mocha_pull", {}), ("shi_ogm_sync", {"source": "own_log"}),
       ("delta_crdt", {}), ("no_map", {}), ("neighbor_relay_syncb", {}), ("all_pairs", {})]


def _env(share, options, raw_obs):
    return Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy=share, share_options=options,
                   protocol=ProtocolConfig("e2e_message_arq", encoding="compact"), raw_obs=raw_obs, **SMALL)


def _step(env, pol):
    w = env.action_width
    return env.step([(int(v) % w, int(v) // w) for v in pol.act(env)])


def test_raw_obs_updated_before_enqueue():
    """열기와 닫기 모두 원시 관측 갱신이 발행보다 먼저다. MARBLE형 S-OBS-M은 t = 0 초기 센싱으로 첫 diff를 만든다."""
    env = _env("marble_diff", {"source": "raw", "diff_s": 10.0}, raw_obs=True)
    calls = []
    raw_update, enqueue = env._gen3_raw_update, env._gen3_enqueue

    def spy_raw():
        calls.append("raw")
        return raw_update()

    def spy_enqueue(comm_state, t_s):
        calls.append(("enqueue", sum(len(log) for log in env.raw_log)))
        return enqueue(comm_state, t_s)

    env._gen3_raw_update, env._gen3_enqueue = spy_raw, spy_enqueue
    env.reset(seed=3)
    assert calls[0] == "raw" and calls[1][0] == "enqueue" and calls[1][1] > 0       # t = 0 기록이 첫 발행 전에 있다
    assert env._gen3_share.counts["diffs_created"] >= 1
    _step(env, FrontierBaseline("r0_nearest"))
    pairs = list(zip(calls[::2], calls[1::2]))
    assert len(pairs) == 1 + env.max_travel_per_decision
    assert all(a == "raw" and b[0] == "enqueue" for a, b in pairs)


@pytest.mark.parametrize("share,options", RAW)
def test_raw_source_requires_raw_obs(share, options):
    assert requires_raw_obs(share, options)
    with pytest.raises(ValueError, match="raw_obs=True"):
        _env(share, options, raw_obs=False)
    env = _env(share, options, raw_obs=True)
    env.reset(seed=2)
    _step(env, FrontierBaseline("r0_nearest"))
    assert sum(len(log) for log in env.raw_log) > 0


@pytest.mark.parametrize("share,options", OWN)
def test_own_source_needs_no_raw_obs(share, options):
    assert not requires_raw_obs(share, options)


def test_raw_obs_ms_reported_only_when_on():
    off = _env("delta_crdt", {}, raw_obs=False)
    off.reset(seed=1)
    _step(off, FrontierBaseline("r0_nearest"))
    assert "raw_obs" not in off.gen3_summary()
    on = _env("delta_crdt", {}, raw_obs=True)
    on.reset(seed=1)
    _step(on, FrontierBaseline("r0_nearest"))
    rec = on.gen3_summary()["raw_obs"]
    assert rec["raw_obs_ms"] > 0.0 and rec["cells"] == [len(log) for log in on.raw_log] and sum(rec["cells"]) > 0


def test_harness_turns_raw_obs_on():
    spec = importlib.util.spec_from_file_location("raw_obs_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    base = ["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0", "--max-maps", "1", "--encoding",
            "compact", "--dry-run", "--share", "marble_diff"]
    assert h.build_plan(h.make_parser().parse_args(base + ["--share-opts", "source=raw"]))["raw_obs"] is True
    assert h.build_plan(h.make_parser().parse_args(base + ["--share-opts", "source=own"]))["raw_obs"] is False
