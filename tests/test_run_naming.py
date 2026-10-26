import json

import pytest

from run_naming import map_size, name_for_run_dir, run_name_for, split_run_dir


def test_name_starts_with_the_timestamp_then_map_and_agents():
    cfg = {"map_width": 246, "map_height": 146, "num_agents": 64, "run_name": "large64_C3_seed7_2000upd"}
    assert run_name_for("20260930_103000", cfg) == "20260930_103000_246x146_64agents_large64_C3_seed7_2000upd"


def test_train_py_default_run_name_is_left_out():
    cfg = {"map_width": 246, "map_height": 146, "num_agents": 4, "run_name": "masked_ippo_frontier"}
    assert run_name_for("20260929_162719", cfg) == "20260929_162719_246x146_4agents"


def test_default_50x30_with_tiles_means_derive_from_the_tiles():
    assert map_size({"map_tiles_x": 5, "map_tiles_y": 5}) == (246, 146)
    assert map_size({"map_width": 50, "map_height": 30}) == (50, 30)
    assert map_size({}) == (50, 30)


def test_names_sort_in_training_order():
    names = [run_name_for(ts, {"num_agents": 4}) for ts in ("20260930_025428", "20260929_162719", "20260929_144534")]
    assert sorted(names) == [names[2], names[1], names[0]]


def test_bad_timestamp_is_refused():
    with pytest.raises(ValueError):
        run_name_for("2026-09-30_10-30", {})


def test_run_dir_round_trip(tmp_path):
    assert split_run_dir("large64_C0_seed7_2000upd_20260930_025428") == ("large64_C0_seed7_2000upd", "20260930_025428")
    assert split_run_dir("active_exploration") is None
    run_dir = tmp_path / "large64_C0_seed7_2000upd_20260930_025428"
    run_dir.mkdir()
    (run_dir / "config.json").write_text(json.dumps({"map_width": 246, "map_height": 146, "num_agents": 64,
                                                     "run_name": "large64_C0_seed7_2000upd"}), encoding="utf-8")
    assert name_for_run_dir(run_dir) == "20260930_025428_246x146_64agents_large64_C0_seed7_2000upd"
