"""Gen.3.6: 조건의 선택 필드 ``protocol_params``. 기본(없음)이면 직렬화, 키, 단위 이름, 행 키가 이전과 같다."""
import importlib.util
import json
from pathlib import Path

import pytest

from sim2d_gen3.experiment import levels
from sim2d_gen3.experiment.levels import LinkCondition, get_condition, protocol_config
from sim2d_gen3.nbtools import benchmark as nbb
from sim2d_gen3.transport import LIKE_FIELDS

ROOT = Path(__file__).resolve().parents[2]


def _harness():
    spec = importlib.util.spec_from_file_location("pp_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_allowed_keys_cover_protocol_constants():
    assert set(LIKE_FIELDS) | {"ack_timeout_s", "max_retries"} == set(levels.PROTOCOL_PARAM_KEYS)


def test_default_leaves_serialization_and_key_unchanged():
    c = LinkCondition("x", "rate1e4", "e2e_message_arq", "compact")
    assert "protocol_params" not in c.as_dict()
    assert c.key() == ("rate1e4", "e2e_message_arq", "compact", "I0")
    assert get_condition("legacy_rate100").key() == ("rate1e4", "e2e_message_arq", "json", "I0")
    assert LinkCondition("x", "rate1e4", "e2e_message_arq", protocol_params={}) == LinkCondition("x", "rate1e4", "e2e_message_arq")


def test_params_roundtrip_and_distinct_key():
    custom = {"t3": {"profile": "rate1e4", "protocol": "tcp_like", "encoding": "compact",
                     "protocol_params": {"tcp_initial_rto_s": 3.0}}}
    c = get_condition("t3", custom)
    assert c.as_dict()["protocol_params"] == {"tcp_initial_rto_s": 3.0}
    again = get_condition("t3", {"t3": c.as_dict()})
    assert again == c and again.key() == c.key()
    plain = LinkCondition("t", "rate1e4", "tcp_like", "compact")
    assert c.key() != plain.key()
    other = LinkCondition("u", "rate1e4", "tcp_like", "compact", protocol_params={"tcp_initial_rto_s": 1.0})
    assert other.key() != c.key()
    same = LinkCondition("v", "rate1e4", "tcp_like", "compact", protocol_params=[("tcp_initial_rto_s", 3.0)])
    assert same.key() == c.key()
    hash(c)                                                      # 동결 데이터클래스가 해시 가능하다
    share = LinkCondition("s", "rate1e4", "tcp_like", "compact", share="neighbor_relay", protocol_params={"heartbeat_s": 2.0})
    assert share.key()[4] == "neighbor_relay" and share.key()[5].startswith("params:")


def test_unknown_key_and_bad_value_rejected():
    with pytest.raises(ValueError, match="알 수 없는 키"):
        LinkCondition("x", "rate1e4", "tcp_like", protocol_params={"tcp_initial_rtt_s": 3.0})
    with pytest.raises(ValueError):
        LinkCondition("x", "rate1e4", "tcp_like", protocol_params={"name": "unreliable"})
    with pytest.raises(ValueError):
        LinkCondition("x", "rate1e4", "tcp_like", protocol_params={"heartbeat_s": [1, 2]})
    with pytest.raises(ValueError):
        levels.register_condition("bad", "rate1e4", "tcp_like", protocol_params={"history_depth": 0}, replace=True)
    with pytest.raises(ValueError):
        get_condition("z", {"z": {"profile": "rate1e4", "protocol": "tcp_like", "protocol_params": {"nope": 1}}})
    levels.LEVELS.pop("bad", None)


def test_params_reach_protocol_config_and_win_over_legacy_overrides():
    c = LinkCondition("a", "rate1e4", "e2e_message_arq", "compact", protocol_params={"ack_timeout_s": 5.0})
    assert protocol_config(c).ack_timeout_s == 5.0                         # legacy 덮어쓰기(10초)보다 우선
    assert protocol_config(LinkCondition("b", "rate1e4", "e2e_message_arq")).ack_timeout_s == 10.0
    d = LinkCondition("d", "rate1e4", "dds_reliable_like", protocol_params={"durability": "volatile"})
    cfg = protocol_config(d)
    assert cfg.durability == "volatile" and cfg.heartbeat_s == 10.0        # 겹치지 않는 legacy 덮어쓰기는 그대로
    t = protocol_config(LinkCondition("t", "rate1e4", "tcp_like", protocol_params={"tcp_initial_rto_s": 3.0}))
    assert t.tcp_initial_rto_s == 3.0


def test_harness_make_protocol_and_cli():
    h = _harness()
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0",
                                       "--protocol", "tcp_like", "--link-profile", "rate1e4",
                                       "--protocol-params", '{"tcp_initial_rto_s": 3.0}'])
    assert h.make_protocol(args, "tcp_like", "rate1e4").tcp_initial_rto_s == 3.0
    plain = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0"])
    assert plain.protocol_params is None
    assert h.make_protocol(plain, "tcp_like", "rate1e4").tcp_initial_rto_s == 10.0
    bad = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0",
                                      "--protocol-params", '{"zzz": 1}'])
    with pytest.raises(ValueError):
        h.make_protocol(bad, "tcp_like", "rate1e4")


def _plan(conds, custom=None):
    models = [nbb.ModelSpec(label="R1", kind="baseline", policy="r1_local_window", rules="off")] \
        if hasattr(nbb, "ModelSpec") else None
    return nbb.make_plan(models=models, conditions=conds, split="val_v2", maps=["m0"], seeds=[0], n_robots=16,
                         map_profile=16, horizon=1200, target_coverage=0.95, spawn_mode="random", routing="etx",
                         custom_conditions=custom)


def test_plan_units_carry_params_only_when_set():
    base = LinkCondition("base", "rate1e4", "tcp_like", "compact")
    tuned = LinkCondition("tuned", "rate1e4", "tcp_like", "compact", protocol_params={"tcp_initial_rto_s": 3.0})
    plan = _plan([base, tuned])
    by = {u["condition"]: u for u in plan["units"]}
    assert "protocol_params" not in by["base"] and by["tuned"]["protocol_params"] == {"tcp_initial_rto_s": 3.0}
    assert by["base"]["unit_id"] != by["tuned"]["unit_id"]
    again = _plan([base])
    assert again["units"][0]["unit_id"] == by["base"]["unit_id"]            # 기본 단위 이름은 params 없는 계획과 같다
    json.dumps(plan)


def test_unit_args_pass_params_to_harness():
    spec = importlib.util.spec_from_file_location("pp_run_benchmark", ROOT / "scripts" / "gen3" / "run_benchmark.py")
    rb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rb)
    h = _harness()
    plan = {"split": "val_v2", "maps": ["m0"], "n_robots": 16, "horizon": 1200}
    unit = {"policy": "r1_local_window", "rules": "off", "profile": "rate1e4", "protocol": "tcp_like",
            "encoding": "compact", "seed": 0, "protocol_params": {"tcp_initial_rto_s": 3.0}}
    args = rb.unit_args(h, plan, unit, None)
    assert json.loads(args.protocol_params) == {"tcp_initial_rto_s": 3.0}
    unit.pop("protocol_params")
    assert rb.unit_args(h, plan, unit, None).protocol_params is None


def test_slim_row_key_matches_condition_key():
    tuned = LinkCondition("tuned", "rate1e4", "tcp_like", "compact", protocol_params={"tcp_initial_rto_s": 3.0})
    names = nbb.condition_key_map({"tuned": tuned.as_dict()})
    assert names[tuned.key()] == "tuned"
