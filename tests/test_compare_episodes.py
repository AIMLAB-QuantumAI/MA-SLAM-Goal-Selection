"""Tests for scripts/compare_episodes.py (docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md checklist item 9):
grid parsing, preset validation, the aggregation functions, and one end-to-end smoke run of the real CLI."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("compare_episodes", ROOT / "scripts" / "compare_episodes.py")
compare_episodes = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault("compare_episodes", compare_episodes)
_SPEC.loader.exec_module(compare_episodes)


# ------------------------------------------------------------------------------------------------------- grid parsing
def test_parse_int_list_accepts_a_comma_separated_list():
    assert compare_episodes._parse_int_list("4,16,64", "--agent-counts") == [4, 16, 64]


@pytest.mark.parametrize("text", ["", "0,4", "-1", "a,b"])
def test_parse_int_list_rejects_bad_input(text):
    with pytest.raises(ValueError, match="--agent-counts"):
        compare_episodes._parse_int_list(text, "--agent-counts")


def test_parse_map_tiles_accepts_ntxn_tokens():
    assert compare_episodes._parse_map_tiles("1x1,3x3,5x5") == [(1, 1), (3, 3), (5, 5)]


@pytest.mark.parametrize("text", ["", "1x1,bogus", "0x1", "1x0"])
def test_parse_map_tiles_rejects_bad_input(text):
    with pytest.raises(ValueError, match="map.tiles"):
        compare_episodes._parse_map_tiles(text)


def test_parse_fault_presets_accepts_known_names():
    assert compare_episodes._parse_fault_presets("none,shutdown_light") == ["none", "shutdown_light"]


def test_parse_fault_presets_rejects_unknown_names():
    with pytest.raises(ValueError, match="unknown fault preset"):
        compare_episodes._parse_fault_presets("none,not_a_preset")


def test_build_grid_is_the_full_cross_product():
    grid = compare_episodes.build_grid([4, 16], ["none", "shutdown_light"], [(1, 1)])
    assert len(grid) == 4
    assert {(c.agent_count, c.fault_preset) for c in grid} == {(4, "none"), (4, "shutdown_light"),
                                                                (16, "none"), (16, "shutdown_light")}


def test_grid_cell_key_uses_the_resolved_map_size_not_the_tile_grid():
    cell = compare_episodes.GridCell(agent_count=4, fault_preset="none", map_tiles=(3, 3))
    assert cell.key == "agents=4,fault=none,map=148x88"


# ------------------------------------------------------------------------------------------------ expected fault rate
def test_expected_fault_events_nominal_is_zero_for_the_none_preset():
    assert compare_episodes.expected_fault_events_nominal(4, 120, "none") == 0.0


def test_expected_fault_events_nominal_matches_the_documented_worked_example():
    # docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md section 0: N=4, shutdown_light, T=120 -> 0.24
    assert compare_episodes.expected_fault_events_nominal(4, 120, "shutdown_light") == pytest.approx(0.24)


# -------------------------------------------------------------------------------------------------------- aggregation
def _fake_episode(coverage, reward=10.0, steps=50, outcome="success", travel=(5.0, 5.0)):
    zero_terms = {term: 0.0 for term in compare_episodes.TEAM_SCALING_ELIGIBLE_TERMS}
    return {
        "final_coverage": coverage, "episode_reward": reward, "steps": steps, "total_invalid_goals": 0,
        "total_collisions": 0, "agent_travel_cells_approx": list(travel), "outcome": outcome,
        "fault_preset": "none", "expected_fault_events_nominal": 0.0,
        "scaling_term_sums": dict(zero_terms), "scaling_term_sums_per_step": dict(zero_terms),
    }


def test_aggregate_cell_computes_mean_and_std():
    episodes = [_fake_episode(0.9), _fake_episode(1.0)]
    entry = compare_episodes.aggregate_cell("cell", episodes, seeds_per_cell=2)
    assert entry["coverage"]["mean"] == pytest.approx(0.95)
    assert entry["coverage"]["min"] == pytest.approx(0.9) and entry["coverage"]["max"] == pytest.approx(1.0)
    assert entry["n_episodes"] == 2
    assert entry["outcomes"] == {"success": 2, "truncated_horizon": 0, "fleet_lost": 0}


def test_aggregate_cell_flags_high_variance():
    low_cv = [_fake_episode(0.94), _fake_episode(0.95), _fake_episode(0.96)]
    high_cv = [_fake_episode(0.5), _fake_episode(0.9), _fake_episode(0.99)]
    assert not compare_episodes.aggregate_cell("c", low_cv, 3)["high_variance"]
    assert compare_episodes.aggregate_cell("c", high_cv, 3)["high_variance"]


def test_aggregate_cell_flags_underpowered_only_for_nonzero_fault_presets():
    none_eps = [dict(_fake_episode(0.9), fault_preset="none", expected_fault_events_nominal=0.0)]
    weak_eps = [dict(_fake_episode(0.9), fault_preset="shutdown_light", expected_fault_events_nominal=0.06)]
    strong_eps = [dict(_fake_episode(0.9), fault_preset="shutdown_light", expected_fault_events_nominal=3.0)]
    assert not compare_episodes.aggregate_cell("c", none_eps, 10)["underpowered"]  # "none" is exempt
    assert compare_episodes.aggregate_cell("c", weak_eps, 10)["underpowered"]      # 0.06*10=0.6 < 5
    assert not compare_episodes.aggregate_cell("c", strong_eps, 10)["underpowered"]  # 3.0*10=30 >= 5


def test_write_summary_csv_round_trips_the_cell_key(tmp_path):
    summary = [compare_episodes.aggregate_cell("agents=4,fault=none,map=50x30", [_fake_episode(0.9)], 1)]
    out = tmp_path / "summary.csv"
    compare_episodes.write_summary_csv(summary, out)
    text = out.read_text(encoding="utf-8")
    assert "agents=4,fault=none,map=50x30" in text
    assert "coverage_mean" in text.splitlines()[0]


# --------------------------------------------------------------------------------------------------------- end to end
def test_end_to_end_smoke_writes_all_four_outputs(tmp_path):
    compare_episodes.main([
        "--policy", "random", "--agent-counts", "2", "--fault-presets", "none", "--map-tiles", "1x1",
        "--seeds-per-cell", "1", "--tag", "smoke", "--out-dir", str(tmp_path),
    ])
    out = tmp_path / "smoke"
    for name in ("grid.json", "episodes.jsonl", "summary.json", "summary.csv"):
        assert (out / name).exists(), name

    grid = json.loads((out / "grid.json").read_text(encoding="utf-8"))
    assert grid["n_cells"] == 1 and grid["seeds_per_cell"] == 1

    episode = json.loads((out / "episodes.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert episode["agent_count"] == 2 and episode["fault_preset"] == "none"
    assert episode["outcome"] in ("success", "truncated_horizon", "fleet_lost")
    assert len(episode["agent_travel_cells_approx"]) == 2
    assert len(episode["agent_status_fraction"]) == 2 and len(episode["agent_status_fraction"][0]) == 3
    assert np.allclose(np.sum(episode["agent_status_fraction"], axis=1), 1.0)

    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert len(summary) == 1 and summary[0]["n_episodes"] == 1


# ------------------------------------------------------------------------------------------------- custom conditions
def test_parse_conditions_accepts_inline_json_and_a_json_file(tmp_path):
    spec = {"none": {}, "act": {"fault_json": {"actuator_rate": 0.002}},
            "los": {"comm_preset": "mesh", "comm_json": {"require_los": True}}}
    inline = compare_episodes._parse_conditions(json.dumps(spec))
    path = tmp_path / "conditions.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    from_file = compare_episodes._parse_conditions(str(path))
    assert inline == from_file
    assert [c.name for c in inline] == ["none", "act", "los"]
    assert inline[0].fault_preset == "none" and inline[0].fault_json is None and inline[0].comm_preset is None
    assert json.loads(inline[1].fault_json) == {"actuator_rate": 0.002}
    assert inline[2].comm_preset == "mesh" and json.loads(inline[2].comm_json) == {"require_los": True}


@pytest.mark.parametrize("text", [
    "{}", "[]", '{"a": {"fault_preset": "nope"}}', '{"a": {"comm_preset": "nope"}}', '{"a": {"typo": 1}}',
    '{"a": {"fault_json": {"no_such_field": 1}}}', '{"a": {"fault_json": {"hazard_growth": -1}}}',
])
def test_parse_conditions_rejects_bad_input(text):
    with pytest.raises((ValueError, TypeError)):
        compare_episodes._parse_conditions(text)


def test_build_grid_with_conditions_names_the_cells_after_the_conditions():
    conditions = compare_episodes._parse_conditions('{"none": {}, "act": {"fault_json": {"actuator_rate": 0.002}}}')
    grid = compare_episodes.build_grid([16], ["shutdown_light"], [(5, 5)], conditions)
    assert [c.key for c in grid] == ["agents=16,fault=none,map=246x146", "agents=16,fault=act,map=246x146"]
    assert grid[1].fault_preset == "none" and json.loads(grid[1].fault_json) == {"actuator_rate": 0.002}


def test_underpowered_uses_the_resolved_rate_or_the_observed_events():
    def episode(rate, enabled, expected, observed):
        return dict(_fake_episode(0.9), fault_preset="none", fault_rate_per_agent_step=rate, faults_enabled=enabled,
                    expected_fault_events_nominal=expected, observed_fault_events=[{}] * observed)
    assert not compare_episodes.aggregate_cell("c", [episode(0.0, False, 0.0, 0)], 10)["underpowered"]
    assert compare_episodes.aggregate_cell("c", [episode(0.002, True, 0.3, 0)], 10)["underpowered"]       # 3 < 5
    assert not compare_episodes.aggregate_cell("c", [episode(0.002, True, 0.6, 0)], 10)["underpowered"]   # 6 >= 5
    # collision/wear/schedule only: no rate, the observed events decide
    assert compare_episodes.aggregate_cell("c", [episode(0.0, True, 0.0, 2)], 10)["underpowered"]
    entry = compare_episodes.aggregate_cell("c", [episode(0.0, True, 0.0, 7)], 10)
    assert not entry["underpowered"] and entry["observed_fault_events_total"] == 7


def test_a_checkpoint_fault_json_does_not_leak_into_a_none_cell():
    base = compare_episodes.PPOConfig(fault_json=json.dumps({"actuator_rate": 1.0}), max_episode_steps=4)
    cell = compare_episodes.GridCell(2, "none", (1, 1))
    import torch
    episode = compare_episodes.run_episode(cell, 0, "random", None, {}, base, torch.device("cpu"), "grid")
    assert episode["faults_enabled"] is False and episode["observed_fault_events"] == []
    assert episode["fault_json"] is None and episode["expected_fault_events_nominal"] == 0.0


def test_end_to_end_with_conditions_records_the_condition_and_the_events(tmp_path):
    compare_episodes.main([
        "--policy", "random", "--agent-counts", "2", "--map-tiles", "1x1", "--seeds-per-cell", "1",
        "--conditions", json.dumps({"none": {}, "sched": {"fault_json": {"schedule": [[0, 0, "actuator"]]}},
                                    "mesh": {"comm_preset": "mesh", "comm_json": {"comm_range": 5}}}),
        "--tag", "cond", "--out-dir", str(tmp_path),
    ])
    out = tmp_path / "cond"
    episodes = [json.loads(line) for line in (out / "episodes.jsonl").read_text(encoding="utf-8").splitlines()]
    by = {e["condition"]: e for e in episodes}
    assert set(by) == {"none", "sched", "mesh"}
    assert by["none"]["faults_enabled"] is False and by["none"]["observed_fault_events"] == []
    assert by["sched"]["faults_enabled"] is True and by["sched"]["observed_fault_events"][0]["cause"] == "scheduled"
    assert by["mesh"]["comm_preset"] == "mesh" and by["mesh"]["comm_components_mean"] >= 1.0
    grid = json.loads((out / "grid.json").read_text(encoding="utf-8"))
    assert grid["fault_presets"] is None and [c["name"] for c in grid["conditions"]] == ["none", "sched", "mesh"]
    summary = {s["cell"]: s for s in json.loads((out / "summary.json").read_text(encoding="utf-8"))}
    assert summary["agents=2,fault=sched,map=50x30"]["observed_fault_events_total"] == 1
    assert "observed_fault_events_total" in (out / "summary.csv").read_text(encoding="utf-8").splitlines()[0]
