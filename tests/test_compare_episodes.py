"""Tests for scripts/compare_episodes.py (docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md checklist item 9):
grid parsing, preset validation, the aggregation functions, and one end-to-end smoke run of the real CLI."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from sim2d.faults import FaultConfig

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
    "{}", '{"a": {"fault_preset": "nope"}}', '{"a": {"comm_preset": "nope"}}', '{"a": {"typo": 1}}',
    '{"a": {"fault_json": {"no_such_field": 1}}}', '{"a": {"fault_json": {"hazard_growth": -1}}}',
    '{"a": {"comm_json": {"require_los": true}}}',          # comm_json without comm_preset
    '{"bad name!": {}}', '{"": {}}', '{"a,map=x": {}}',      # bad condition names
    '{"none": {}, "none": {"fault_json": {"actuator_rate": 0.1}}}',  # duplicate JSON key
])
def test_parse_conditions_rejects_bad_input(text):
    with pytest.raises((ValueError, TypeError)):
        compare_episodes._parse_conditions(text)


# ------------------------------------------------------------------------------------- comm_json needs comm_preset
def test_parse_conditions_rejects_comm_json_without_comm_preset():
    with pytest.raises(ValueError, match="comm_preset"):
        compare_episodes._parse_conditions(json.dumps({"los": {"comm_json": {"require_los": True}}}))


def test_parse_conditions_accepts_comm_json_with_comm_preset_set_explicitly():
    conditions = compare_episodes._parse_conditions(
        json.dumps({"los": {"comm_preset": "mesh", "comm_json": {"require_los": True}}}))
    assert conditions[0].comm_preset == "mesh" and json.loads(conditions[0].comm_json) == {"require_los": True}


# ------------------------------------------------------------------------------------ condition name/key validation
def test_parse_conditions_rejects_a_duplicate_json_key_even_with_object_pairs_hook_nesting():
    with pytest.raises(ValueError, match="duplicate"):
        compare_episodes._parse_conditions('{"a": {"fault_json": {"actuator_rate": 0.1, "actuator_rate": 0.2}}}')


@pytest.mark.parametrize("name", ["none", "act_1", "a.b", "a+b", "a-b", "A1"])
def test_condition_name_regex_accepts_typical_names(name):
    conditions = compare_episodes._parse_conditions(json.dumps({name: {}}))
    assert conditions[0].name == name


def test_main_rejects_duplicate_grid_cell_keys(tmp_path):
    with pytest.raises(ValueError, match="not unique"):
        compare_episodes.main([
            "--policy", "random", "--agent-counts", "2", "--fault-presets", "none,none", "--map-tiles", "1x1",
            "--seeds-per-cell", "1", "--tag", "dup", "--out-dir", str(tmp_path),
        ])
    assert not (tmp_path / "dup").exists()


# ---------------------------------------------------------------------------------------- pre-validate before a run
def test_validate_grid_rejects_an_out_of_range_schedule_agent_before_any_episode_runs():
    conditions = compare_episodes._parse_conditions(json.dumps({"s": {"fault_json": {"schedule": [[0, 10, "actuator"]]}}}))
    grid = compare_episodes.build_grid([4], ["none"], [(1, 1)], conditions)
    with pytest.raises(ValueError, match="fleet has 4"):
        compare_episodes.validate_grid(grid, compare_episodes.PPOConfig())


def test_validate_grid_accepts_a_schedule_agent_within_range():
    conditions = compare_episodes._parse_conditions(json.dumps({"s": {"fault_json": {"schedule": [[0, 2, "actuator"]]}}}))
    grid = compare_episodes.build_grid([4], ["none"], [(1, 1)], conditions)
    compare_episodes.validate_grid(grid, compare_episodes.PPOConfig())  # must not raise


def test_main_fails_before_writing_any_output_when_a_later_agent_count_is_invalid(tmp_path):
    # the 16-agent cell is fine; the 4-agent cell's schedule names an agent index the fleet does not have -- must be
    # caught before the 16-agent cell (or any cell) runs, not partway through the sweep
    conditions = json.dumps({"s": {"fault_json": {"schedule": [[0, 10, "actuator"]]}}})
    with pytest.raises(ValueError, match="fleet has 4"):
        compare_episodes.main([
            "--policy", "random", "--agent-counts", "16,4", "--map-tiles", "1x1", "--seeds-per-cell", "1",
            "--conditions", conditions, "--tag", "preval", "--out-dir", str(tmp_path),
        ])
    assert not (tmp_path / "preval").exists()


# ---------------------------------------------------------------------------------------------- --conditions input
def test_parse_conditions_treats_non_brace_text_as_a_path_and_strips_a_bom(tmp_path):
    spec = {"none": {}, "act": {"fault_json": {"actuator_rate": 0.002}}}
    path = tmp_path / "COND.JSON"                                       # any .json case
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(spec).encode("utf-8"))  # PowerShell 5.1 Set-Content -Encoding utf8
    conditions = compare_episodes._parse_conditions(str(path))
    assert [c.name for c in conditions] == ["none", "act"]


def test_parse_conditions_raises_file_not_found_for_a_missing_path():
    with pytest.raises(FileNotFoundError, match="--conditions file not found"):
        compare_episodes._parse_conditions("no_such_conditions_file.json")


def test_parse_conditions_treats_text_not_starting_with_a_brace_as_a_path_even_if_it_is_json():
    # "[]" is valid JSON but does not start with "{", so it is a (missing) path, not inline JSON -- this is what lets
    # a real "{"-prefixed .json file's absolute Windows path (e.g. "C:\...") be told apart from inline JSON reliably
    with pytest.raises(FileNotFoundError, match="--conditions file not found"):
        compare_episodes._parse_conditions("[]")


def test_parse_conditions_resolves_a_relative_path_against_the_repo_root_when_not_found_under_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # nothing named this exists under the new cwd
    conditions = compare_episodes._parse_conditions("docs/large_scale/conditions_fault_screen.json")
    assert "ACWH" in [c.name for c in conditions]


# ------------------------------------------------------------------------------------ hazard_growth-aware expectation
def test_hazard_growth_factor_matches_step_randoms_growth_formula():
    assert compare_episodes._hazard_growth_factor(0, 120, 3.0) == pytest.approx(1.0)
    assert compare_episodes._hazard_growth_factor(119, 120, 3.0) == pytest.approx(1.0 + 3.0 * 119 / 120)
    assert compare_episodes._hazard_growth_factor(200, 120, 3.0) == pytest.approx(4.0)  # min(1, ...) caps it
    assert compare_episodes._hazard_growth_factor(5, 120, 0.0) == 1.0    # hazard_growth off
    assert compare_episodes._hazard_growth_factor(5, 0, 3.0) == 1.0      # no max_episode_steps -> no scaling


def test_expected_fault_events_matches_the_flat_rate_when_hazard_growth_is_zero():
    fault = FaultConfig(enabled=True, shutdown_rate=0.01, actuator_rate=0.0)
    assert compare_episodes.expected_fault_events(4, 30, 120, fault) == pytest.approx(4 * 30 * 0.01)


def test_expected_fault_events_is_larger_with_hazard_growth_than_the_flat_rate():
    flat = FaultConfig(enabled=True, actuator_rate=0.001, hazard_growth=0.0)
    grown = FaultConfig(enabled=True, actuator_rate=0.001, hazard_growth=3.0)
    flat_total = compare_episodes.expected_fault_events(4, 120, 120, flat)
    grown_total = compare_episodes.expected_fault_events(4, 120, 120, grown)
    assert flat_total == pytest.approx(4 * 120 * 0.001)
    assert grown_total > flat_total                     # hazard_growth must not be silently ignored (old behaviour)
    assert grown_total == pytest.approx(4 * 0.001 * sum(1.0 + 3.0 * i / 120 for i in range(120)))


def test_expected_fault_events_is_zero_without_faults():
    assert compare_episodes.expected_fault_events(4, 30, 120, None) == 0.0
    assert compare_episodes.expected_fault_events(4, 30, 120, FaultConfig(enabled=False)) == 0.0


def test_underpowered_with_collision_or_wear_alongside_a_rate_uses_the_larger_of_expected_and_observed():
    def episode(expected, observed, collision=False, wear=False):
        return dict(_fake_episode(0.9), fault_preset="none", fault_rate_per_agent_step=0.002, faults_enabled=True,
                    expected_fault_events_nominal=expected, observed_fault_events=[{}] * observed,
                    fault_collision_breakdown=collision, fault_wear_enabled=wear)
    # expected alone says underpowered (0.3*10=3 < 5), but 6 observed events say otherwise
    entry = compare_episodes.aggregate_cell("c", [episode(0.3, 6, collision=True)], 10)
    assert not entry["underpowered"] and entry["observed_fault_events_total"] == 6
    # neither expected nor observed clears the threshold
    entry = compare_episodes.aggregate_cell("c", [episode(0.3, 1, wear=True)], 10)
    assert entry["underpowered"]
    # without collision_breakdown/wear_enabled, only the expected total (from the rate) decides, as before
    entry = compare_episodes.aggregate_cell("c", [episode(0.3, 6)], 10)
    assert entry["underpowered"]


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
