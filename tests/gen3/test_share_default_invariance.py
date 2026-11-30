"""Gen.3.6: ``share_policy="all_pairs"`` (the default) reproduces the results recorded before the share switch existed.

``fixtures/share_default_baseline.json`` holds rows read from the diagnostic run ``diag_d1d2_20261124`` (R1 and R1+AB x
nominal / legacy_rate100 json / compact, seed 0, first three maps of val_v2). The same episodes are run again through the
harness and must match D95, steps, coverage, generated and delivered application bytes, attempted bytes and the clock.
The default must also leave the condition serialization, the unit hash and the result row keys unchanged.
"""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIX = json.loads((Path(__file__).parent / "fixtures" / "share_default_baseline.json").read_text(encoding="utf-8"))

# (fixture key, policy, rules, link profile, encoding, number of maps to rerun)
CASES = [
    ("R1__legacy_rate100", "r1_local_window", "off", "rate1e4", "json", 3),
    ("R1__legacy_rate100_compact", "r1_local_window", "off", "rate1e4", "compact", 3),
    ("R1+AB__legacy_rate100", "r1_local_window", "ab", "rate1e4", "json", 1),
    ("R1+AB__legacy_rate100_compact", "r1_local_window", "ab", "rate1e4", "compact", 1),
    ("R1__nominal", "r1_local_window", "off", "wifi5_office", "json", 1),
]


def _harness():
    spec = importlib.util.spec_from_file_location("share_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(tmp_path, policy, rules, profile, encoding, n_maps, extra=()):
    h = _harness()
    out = tmp_path / "rows.jsonl"
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", policy, "--rules", rules, "--link-profile", profile,
                                       "--protocol", "e2e_message_arq", "--encoding", encoding, "--seeds", "0",
                                       "--max-maps", str(n_maps), "--out", str(out), *extra])
    return h.run(args)


@pytest.mark.parametrize("key,policy,rules,profile,encoding,n_maps", CASES)
def test_default_share_matches_recorded_rows(tmp_path, key, policy, rules, profile, encoding, n_maps):
    rows = _run(tmp_path, policy, rules, profile, encoding, n_maps)
    assert len(rows) == n_maps
    for row, ref in zip(rows, FIX[key]):
        assert row["map_id"] == ref["map_id"] and row["seed"] == ref["seed"]
        assert "share_policy" not in row
        assert "share_policy" not in row["conditions"]
        assert row["d95"] == ref["d95"] and row["steps"] == ref["steps"]
        assert row["coverage"] == pytest.approx(ref["coverage"], abs=0, rel=0)
        assert row["collisions"] == ref["collisions"]
        g = row["gen2"]
        assert g["micro_steps"] == ref["micro_steps"]
        assert g["transport"]["app_bytes_generated"] == ref["app_bytes_generated"]
        assert g["transport"]["app_bytes_delivered"] == ref["app_bytes_delivered"]
        assert g["transport"]["bytes_attempted"] == ref["bytes_attempted"]
        assert g["share"]["policy"] == "all_pairs" and g["share"]["rewinds"] == 0


def test_default_share_leaves_serialization_and_hashes_unchanged():
    from sim2d_gen3.experiment import levels
    from sim2d_gen3.nbtools import benchmark as nb
    cond = levels.get_condition("legacy_rate100")
    assert cond.share == "all_pairs"
    assert "share" not in cond.as_dict()
    assert cond.key() == ("rate1e4", "e2e_message_arq", "json", "I0")
    custom = {"x": {"profile": "rate1e4", "protocol": "e2e_message_arq", "encoding": "json"}}
    assert levels.get_condition("x", custom).key() == cond.key()
    model = nb.ModelSpec(label="R1", kind="baseline", policy="r1_local_window", rules="off")
    plan = nb.make_plan(models=[model], conditions=[cond], split="val_v2", maps=["m0"], seeds=[0], n_robots=4, horizon=10)
    unit = plan["units"][0]
    assert "share" not in unit and "share" not in plan["conditions"][0]
    # values computed with the code of the base worktree (before the share switch existed)
    assert unit["unit_id"] == "R1__legacy_rate100__s0__84ed7410f0fe" and plan["plan_id"] == "b6b077e20544"


def test_non_default_share_is_written_to_plan_and_row_key(tmp_path):
    from sim2d_gen3.experiment import levels
    from sim2d_gen3.nbtools import benchmark as nb
    cond = levels.register_condition("legacy_rate100_relay_test", "rate1e4", "e2e_message_arq", share="neighbor_relay",
                                     replace=True, deep=False)
    base = levels.get_condition("legacy_rate100")
    assert cond.key() != base.key() and cond.as_dict()["share"] == "neighbor_relay"
    model = nb.ModelSpec(label="R1", kind="baseline", policy="r1_local_window", rules="off")
    plan = nb.make_plan(models=[model], conditions=[base, cond], split="val_v2", maps=["m0"], seeds=[0], n_robots=4, horizon=10)
    ids = {u["condition"]: u for u in plan["units"]}
    assert ids["legacy_rate100"]["unit_id"] != ids["legacy_rate100_relay_test"]["unit_id"]
    assert ids["legacy_rate100_relay_test"]["share"] == "neighbor_relay" and "share" not in ids["legacy_rate100"]
    levels.LEVELS.pop("legacy_rate100_relay_test")
    with pytest.raises(ValueError):
        levels.register_condition("bad_share", "rate1e4", "e2e_message_arq", share="nope", deep=False)
