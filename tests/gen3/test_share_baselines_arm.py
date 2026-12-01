"""[Gen.3.7] 공유 옵션의 단일 정규화와 팔 증빙 시험(감사 A-I1의 B3, 명세 5절 C2·C9).

하나의 정책 옵션 스키마(``share.validate_options``)가 CLI, 계획, 조건·단위, 실행 인자, 결과 행까지 같은 값을 만들고, 팔 식별자가
유효 설정(정규화 옵션, 정책 선언의 표현과 direct, 규약 기록의 큐, 프로필 해시, 선언 소스 해시)에서 다시 계산되는지 본다.
"""
import importlib.util
import json
from pathlib import Path

import pytest

from sim2d_gen3.experiment import levels
from sim2d_gen3.experiment.levels import LinkCondition
from sim2d_gen3.link_profiles import get_profile, profile_hash
from sim2d_gen3.share import validate_options
from sim2d_gen3.share_baselines import arm as arm_mod
from sim2d_gen3.share_baselines.arm import (arm_id_from_setting, arm_id_of_identity, arm_identity,
                                            arm_identity_from_setting, arm_traits, check_arm_runtime, protocol_for)
from sim2d_gen3.transport import protocol_record

ROOT = Path(__file__).resolve().parents[2]
BASE = ["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0", "--max-maps", "1"]
RUN = BASE + ["--agents", "4", "--horizon", "3", "--link-profile", "rate1e4", "--encoding", "compact"]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _harness():
    return _load("arm_eval_suite", "scripts/gen3/eval_suite.py")


# ------------------------------------------------------------------------------------------------ 옵션 정규화(C2)
def test_share_opts_single_schema():
    h = _harness()
    opts = h.parse_share_opts("neighbor_relay_syncb", "block=8,sync_period=40")
    assert opts == {"block": 8, "sync_period": 40.0} and type(opts["block"]) is int
    relay = h.parse_share_opts("neighbor_relay_prio", "i0_positions=false,sort_cells=true,hold_s=none,"
                                                      "position_receive_prob=0.5")
    assert relay == {"hold_s": None, "i0_positions": False, "position_receive_prob": 0.5, "sort_cells": True}
    assert type(relay["i0_positions"]) is bool and type(relay["sort_cells"]) is bool
    for bad in ("i0_positions=2", "sort_cells=yes", "block=8.5", "near_cells=nan", "cap=true", "block=true"):
        with pytest.raises(ValueError):
            h.parse_share_opts("neighbor_relay_syncb", bad)
    with pytest.raises(ValueError):
        h.parse_share_opts("all_pairs", "cap=1")
    assert h.parse_share_opts("all_pairs", "") == {}
    assert validate_options("neighbor_relay_syncb", {"block": 8.0}) == {"block": 8}
    for share, given in (("neighbor_relay_prio", relay), ("delta_crdt", {"gc": "off", "period_s": 2.5}),
                         ("shi_ogm_sync", {"representation": "shi_r"}), ("neighbor_relay_syncb", {"block": 8})):
        norm = validate_options(share, given)
        assert h.parse_share_opts(share, h.format_share_opts(norm)) == norm          # 실행 인자 왕복


def test_plan_carries_normalized_options_and_arms(capsys):
    h = _harness()
    args = h.make_parser().parse_args(BASE + ["--share", "neighbor_relay_syncb", "--share-opts", "block=8",
                                              "--link-profile", "rate1e4,wifi5_office", "--encoding", "json",
                                              "--dry-run"])
    plan = h.build_plan(args)
    assert plan["share"] == "neighbor_relay_syncb" and plan["share_options"] == {"block": 8}
    assert type(plan["_share"][1]["block"]) is int
    assert set(plan["arms"]) == {"rate1e4|e2e_message_arq", "wifi5_office|e2e_message_arq"}
    arm = plan["arms"]["rate1e4|e2e_message_arq"]
    ident = arm["identity"]
    assert ident["representation"] == "json" and ident["direct"] is False and ident["share_options"] == {"block": 8}
    assert arm_id_of_identity(ident) == arm["arm_id"]
    assert plan["arms"]["wifi5_office|e2e_message_arq"]["arm_id"] != arm["arm_id"]
    assert h.run(args) == []                                                          # dry-run 출력에 팔이 있다
    printed = json.loads(capsys.readouterr().out)
    assert printed["arms"]["rate1e4|e2e_message_arq"]["arm_id"] == arm["arm_id"] and printed["share_options"] == {"block": 8}
    default = h.build_plan(h.make_parser().parse_args(BASE + ["--dry-run"]))
    assert not {"share", "share_options", "arms"} & set(default)                     # 기본 계획은 키를 늘리지 않는다


# ------------------------------------------------------------------------------------------------ 행(C9)
def test_rows_record_arm_and_empty_options(tmp_path):
    h = _harness()
    rows = {}
    for share, opts in (("neighbor_relay", ""), ("no_map", ""), ("delta_crdt", "period_s=2")):
        extra = ["--share", share] + (["--share-opts", opts] if opts else [])
        rows[share] = h.run(h.make_parser().parse_args(RUN + extra + ["--out", str(tmp_path / f"{share}.jsonl")]))[0]
    relay = rows["neighbor_relay"]
    assert relay["share_options"] == {} and relay["arm_identity"]["representation"] == "compact"
    assert relay["arm_identity"]["direct"] is False
    assert rows["no_map"]["share_options"] == {} and rows["no_map"]["arm_identity"]["representation"] == "none"
    assert rows["no_map"]["arm_identity"]["direct"] is False
    dc = rows["delta_crdt"]
    assert dc["share_options"] == {"period_s": 2.0} and dc["arm_identity"]["direct"] is True
    for share, row in rows.items():
        assert row["arm_id"] == arm_id_of_identity(row["arm_identity"])
        setting = {"share": share, "options": row["share_options"], "protocol": "e2e_message_arq", "encoding": "compact"}
        assert arm_identity_from_setting(setting, "rate1e4", source=row["arm_identity"]["source"])["arm_id"] == row["arm_id"]


def test_run_rejects_arm_that_differs_from_plan(tmp_path, monkeypatch):
    h = _harness()
    real = h.plan_arms

    def wrong(args, share, options, profiles, protocols):
        arms = real(args, share, options, profiles, protocols)
        for a in arms.values():
            a["identity"] = dict(a["identity"], share_options={"period_s": 9.0})
            a["arm_id"] = arm_id_of_identity(a["identity"])
        return arms

    monkeypatch.setattr(h, "plan_arms", wrong)
    out = tmp_path / "x.jsonl"
    with pytest.raises(RuntimeError, match="spec C9"):
        h.run(h.make_parser().parse_args(RUN + ["--share", "delta_crdt", "--out", str(out)]))
    assert not out.exists()


# ------------------------------------------------------------------------------------------------ 팔 정체
def test_arm_traits_from_declarations():
    assert arm_traits("no_map", {}, "compact") == {"representation": "none", "direct": False}
    assert arm_traits("neighbor_relay", {}, "json") == {"representation": "json", "direct": False}
    assert arm_traits("neighbor_relay_syncb", {}, "compact") == {"representation": "compact", "direct": False}
    assert arm_traits("delta_crdt", {}, "compact") == {"representation": "compact", "direct": True}
    assert arm_traits("shi_ogm_sync", {"representation": "shi_r"}, "compact") == {"representation": "com3:1", "direct": True}
    rec = protocol_record(protocol_for("e2e_message_arq", "rate1e4", "compact"))
    kw = dict(protocol_record=rec, profile="rate1e4", profile_hash=profile_hash(get_profile("rate1e4")), source="s")
    a = arm_identity(share="neighbor_relay_syncb", share_options={"block": 8}, **kw)
    b = arm_identity(share="neighbor_relay_syncb", share_options={"block": 8.0}, **kw)
    assert a == b and a["identity"]["share_options"] == {"block": 8}
    json_rec = protocol_record(protocol_for("e2e_message_arq", "rate1e4", "json"))
    c = arm_identity(share="neighbor_relay_syncb", share_options={"block": 8}, **dict(kw, protocol_record=json_rec))
    assert c["arm_id"] != a["arm_id"] and c["identity"]["representation"] == "json"
    with pytest.raises(ValueError):
        arm_id_of_identity({k: v for k, v in a["identity"].items() if k != "direct"})


def test_arm_from_setting_matches_harness_and_checks_declaration():
    h = _harness()
    for profile in ("rate1e4", "wifi5_office"):
        for proto, params in (("e2e_message_arq", None), ("tcp_like", None),
                              ("fragment_selective_repeat", {"queue_discipline": "strict_priority"})):
            argv = BASE + ["--encoding", "compact"] + (["--protocol-params", json.dumps(params)] if params else [])
            ours = protocol_for(proto, profile, "compact", protocol_params=params)
            assert protocol_record(ours) == protocol_record(h.make_protocol(h.make_parser().parse_args(argv), proto, profile))
    setting = {"share": "delta_crdt", "options": {"period_s": 2}, "protocol": "e2e_message_arq", "encoding": "compact",
               "representation": "compact", "queue": "fifo", "direct": True}
    assert arm_id_from_setting(setting, "rate1e4") == arm_identity_from_setting(setting, "rate1e4")["arm_id"]
    for key, value in (("direct", False), ("representation", "json"), ("queue", "strict_priority_x")):
        with pytest.raises(ValueError):
            arm_identity_from_setting(dict(setting, **{key: value}), "rate1e4")
    prio = dict(setting, protocol="fragment_selective_repeat", queue="strict_priority")
    assert arm_identity_from_setting(prio, "rate1e4")["identity"]["queue"] == "strict_priority"


def test_check_arm_runtime_direct():
    class _T:
        _direct = {(0, 1, 2, 3, 1)}

    class _E:
        def __init__(self):
            self._transport = _T()

    with pytest.raises(RuntimeError, match="direct=False"):
        check_arm_runtime(_E(), {"share": "neighbor_relay", "direct": False})
    check_arm_runtime(_E(), {"share": "delta_crdt", "direct": True})


def test_arm_source_set_declared():
    files = arm_mod.arm_source_files_sha256()
    assert tuple(files) == arm_mod.ARM_SOURCE_FILES and len(arm_mod.arm_source_sha256()) == 64
    assert "sim2d_gen3/share_baselines/arm.py" in files and "sim2d_gen3/share_baselines/shi_codec.py" in files
    decl = (ROOT / "generations" / "revisions" / "Gen.3.7.md").read_text(encoding="utf-8")
    assert "ARM_SOURCE_FILES" in decl and "--source-only" in decl


# ------------------------------------------------------------------------------------------------ 조건·단위(levels, 실행기)
def test_condition_share_options_and_keys():
    plain = LinkCondition("x", "rate1e4", "e2e_message_arq", "compact", share="neighbor_relay_syncb")
    assert plain.key() == ("rate1e4", "e2e_message_arq", "compact", "I0", "neighbor_relay_syncb")   # 기존 키 그대로
    assert "share_options" not in plain.as_dict()
    opt = LinkCondition("x", "rate1e4", "e2e_message_arq", "compact", share="neighbor_relay_syncb",
                        share_options={"block": 8.0})
    assert opt.share_options == (("block", 8),) and opt.as_dict()["share_options"] == {"block": 8}
    assert opt.key() == plain.key() + ('share_opts:{"block":8}',)
    for bad in ({"bogus": 1}, {"block": "x"}):
        with pytest.raises(ValueError):
            LinkCondition("x", "rate1e4", "e2e_message_arq", "compact", share="neighbor_relay_syncb", share_options=bad)
    with pytest.raises(ValueError):
        LinkCondition("x", "rate1e4", "e2e_message_arq", "compact", share_options={"cap": 1})
    custom = {"c": {"profile": "rate1e4", "protocol": "e2e_message_arq", "encoding": "compact",
                    "share": "delta_crdt", "share_options": {"period_s": 2}}}
    assert levels.get_condition("c", custom).share_options == (("period_s", 2.0),)
    for cond in levels.LEVELS.values():
        assert not cond.share_options and "share_options" not in cond.as_dict()


def test_unit_args_pass_share_options():
    rb = _load("arm_run_benchmark", "scripts/gen3/run_benchmark.py")
    h = rb.load_harness()
    cond = {"name": "c", "share": "neighbor_relay_syncb", "share_options": {"block": 8, "sort_cells": True}}
    plan = {"split": "val_v2", "maps": ["m"], "n_robots": 4, "horizon": 3, "conditions": [cond]}
    unit = {"unit_id": "u", "policy": "r1_local_window", "rules": "off", "profile": "rate1e4",
            "protocol": "e2e_message_arq", "encoding": "compact", "seed": 0, "condition": "c",
            "share": "neighbor_relay_syncb"}
    args = rb.unit_args(h, plan, unit, None)
    assert args.share == "neighbor_relay_syncb"
    assert h.parse_share_opts(args.share, args.share_opts) == {"block": 8, "sort_cells": True}
    assert rb.unit_args(h, plan, dict(unit, share_options={"block": 8.0, "sort_cells": "true"}), None).share_opts == args.share_opts
    with pytest.raises(ValueError):
        rb.unit_args(h, plan, dict(unit, share_options={"block": 4}), None)
    with pytest.raises(ValueError):
        rb.unit_args(h, plan, dict(unit, share="neighbor_relay"), None)
    plain = dict(unit, condition="d")
    plain.pop("share")
    assert rb.unit_args(h, plan, plain, None).share_opts == ""
