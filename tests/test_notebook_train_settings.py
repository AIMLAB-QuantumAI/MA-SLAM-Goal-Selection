"""TrainSettings (scripts/nb_settings.py): validation, memory estimate, agent id preview and the train.py command line."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from nb_settings import BASE_TILE, MAX_AGENTS, SCALE_PRESETS, TrainSettings  # noqa: E402


def test_defaults_are_the_legacy_configuration():
    s = TrainSettings().validate()
    assert (s.num_agents, s.map_tiles, s.obs_mode, s.execution_mode) == (4, (1, 1), "map", "grid")
    assert s.map_size == BASE_TILE == (50, 30)
    assert s.action_width == 50


@pytest.mark.parametrize("n", [1, 2, 64, 128])
def test_num_agents_bounds_accept(n):
    assert TrainSettings(num_agents=n, obs_mode="local").validate().num_agents == n


@pytest.mark.parametrize("n", [0, -1, 129, 1000, 4.0, True, "4", None])
def test_num_agents_bounds_reject(n):
    with pytest.raises(ValueError, match="num_agents"):
        TrainSettings(num_agents=n).validate()


@pytest.mark.parametrize("bad", [
    dict(map_tiles=(0, 5)), dict(map_tiles=(5,)), dict(map_tiles=(5, 2.5)), dict(obs_mode="global"), dict(neighbor_obs="some"),
    dict(execution_mode="dynamic"), dict(spawn_mode="grid"), dict(obs_mode="local", local_window=32), dict(obs_mode="local", local_window=7),
    dict(knn_k=-1), dict(knn_k=33), dict(total_updates=0), dict(rollout_steps=-3), dict(hidden_dim=100), dict(seed=True),
    dict(aux_obs=True, knn_k=0),
])
def test_invalid_settings_raise_value_error(bad):
    with pytest.raises(ValueError):
        TrainSettings(**bad).validate()


def test_map_size_agrees_with_the_map_builder():
    """nb_settings avoids importing numba, so it repeats the shared-wall size formula; this ties it to sim2d.maps."""
    from sim2d.maps import tiled_shape
    for tiles in ((1, 1), (2, 3), (5, 5), (10, 1)):
        height, width = tiled_shape(tiles)
        assert TrainSettings(map_tiles=tiles).map_size == (width, height)


def test_map_mode_rollout_memory_guard():
    big = TrainSettings(num_agents=128, map_tiles=(5, 5), obs_mode="map", rollout_steps=128)
    mem = big.estimate_rollout_memory()
    assert mem["cells_per_agent"] == 246 * 146   # neighbouring tiles share one border wall
    assert mem["obs_gib"] == pytest.approx(128 * 128 * 5 * 35916 * 4 / 1024 ** 3)
    with pytest.raises(ValueError, match="obs_mode='local'"):
        big.validate()
    local = TrainSettings(num_agents=128, map_tiles=(5, 5), obs_mode="local", local_window=33, rollout_steps=128)
    assert local.estimate_rollout_memory()["obs_gib"] < 0.5
    assert local.validate() is local
    small_rollout = TrainSettings(num_agents=64, map_tiles=(5, 5), obs_mode="map", rollout_steps=8).validate()
    assert small_rollout.estimate_rollout_memory()["obs_gib"] < 1.0


def test_agent_id_preview_uses_three_digit_ids():
    assert TrainSettings(num_agents=1).agent_ids() == "agent_001"
    assert TrainSettings(num_agents=4).agent_ids() == "agent_001, agent_002, agent_003, agent_004"
    assert TrainSettings(num_agents=128).agent_ids() == "agent_001, agent_002, agent_003, ..., agent_127, agent_128"
    assert MAX_AGENTS == 128


def test_to_args_defaults_and_none_fields_are_omitted():
    args = [str(a) for a in TrainSettings().to_args()]
    assert args[:4] == ["--num-agents", "4", "--map-tiles", "1x1"]
    for omitted in ("--total-updates", "--rollout-steps", "--seed", "--local-window", "--aux-obs", "--no-cuda", "--global-planner",
                    "--reward-json", "--fault-json", "--comm-json"):
        assert omitted not in args
    assert args[args.index("--reward-preset") + 1] == "legacy"
    assert args[args.index("--execution-mode") + 1] == "grid"


def test_to_args_large_scale_local_mode_with_overrides():
    s = TrainSettings(num_agents=128, map_tiles=(5, 5), obs_mode="local", local_window=33, neighbor_obs="knn", knn_k=8, aux_obs=True,
                      reward_preset="v2", reward_overrides={"collision_wall_penalty": -1.5},
                      fault_preset="mixed", fault_overrides={"schedule": [[10, 3, "shutdown"]]}, comm_preset="mesh",
                      total_updates=2000, rollout_steps=32, minibatch_size=256, seed=11, no_cuda=True)
    args = [str(a) for a in s.to_args()]
    assert args[args.index("--map-tiles") + 1] == "5x5"
    assert args[args.index("--local-window") + 1] == "33" and "--aux-obs" in args and "--no-cuda" in args
    assert json.loads(args[args.index("--reward-json") + 1]) == {"collision_wall_penalty": -1.5}
    assert json.loads(args[args.index("--fault-json") + 1]) == {"schedule": [[10, 3, "shutdown"]]}
    assert " " not in args[args.index("--reward-json") + 1]  # compact JSON survives a subprocess argument list
    assert args[args.index("--total-updates") + 1] == "2000" and args[args.index("--seed") + 1] == "11"


def test_to_args_kinematic_stack_only_in_kinematic_mode():
    grid = [str(a) for a in TrainSettings(local_planner="dwa").to_args()]
    assert "--local-planner" not in grid
    kin = TrainSettings(execution_mode="kinematic", global_planner="flow_field", local_planner="dwa", safety_filter="cbf",
                        controller="mpc").validate()
    args = [str(a) for a in kin.to_args()]
    assert [args[args.index(f) + 1] for f in ("--global-planner", "--local-planner", "--safety-filter", "--controller")] == \
        ["flow_field", "dwa", "cbf", "mpc"]


@pytest.mark.parametrize("field, value", [("global_planner", "nope"), ("local_planner", "nope"), ("safety_filter", "nope"), ("controller", "nope")])
def test_unknown_stack_names_are_rejected_in_kinematic_mode(field, value):
    with pytest.raises(ValueError, match="available"):
        TrainSettings(execution_mode="kinematic", **{field: value}).validate()
    TrainSettings(**{field: value}).validate()  # not checked while the grid backend is selected


def test_every_registered_stack_name_is_accepted():
    import controllers
    import planners
    import safety
    for name in planners.available_global_planners():
        TrainSettings(execution_mode="kinematic", global_planner=name).validate()
    for name in planners.available_local_planners():
        TrainSettings(execution_mode="kinematic", local_planner=name).validate()
    for name in controllers.available_controllers():
        TrainSettings(execution_mode="kinematic", controller=name).validate()
    for name in safety.available_safety_filters():
        TrainSettings(execution_mode="kinematic", safety_filter=name).validate()


def test_smoke_copy_is_tiny_and_leaves_the_original_untouched():
    s = TrainSettings(num_agents=16, total_updates=50000, rollout_steps=128, minibatch_size=512, eval_interval=25, max_episode_steps=120)
    t = s.smoke()
    assert (t.total_updates, t.eval_interval, t.num_eval_episodes, t.ppo_epochs) == (2, 1, 1, 1)
    assert t.rollout_steps == 8 and t.minibatch_size == 16 and t.max_episode_steps == 30
    assert t.num_agents == 16 and s.total_updates == 50000 and s.rollout_steps == 128
    assert TrainSettings().smoke().rollout_steps == 8


@pytest.mark.parametrize("name", sorted(SCALE_PRESETS))
def test_every_scale_preset_builds_and_validates(name):
    s = TrainSettings.from_preset(name).validate()
    assert s.num_agents == SCALE_PRESETS[name]["num_agents"]


def test_legacy_presets_differ_only_in_the_agent_count():
    ref = dict(SCALE_PRESETS["legacy_4"])
    for name in ("legacy_16", "legacy_64", "legacy_128"):
        other = dict(SCALE_PRESETS[name])
        assert {k: v for k, v in other.items() if k != "num_agents"} == {k: v for k, v in ref.items() if k != "num_agents"}


def test_large_presets_differ_only_in_the_agent_count():
    ref = dict(SCALE_PRESETS["large_16"])
    for name in ("large_4", "large_64", "large_128"):
        other = dict(SCALE_PRESETS[name])
        assert {k: v for k, v in other.items() if k != "num_agents"} == {k: v for k, v in ref.items() if k != "num_agents"}


def test_notebook_01_default_preset_is_a_known_name():
    """The first cells of notebook 01 must run as shipped: SCALE_PRESET has to name an existing preset (or be None)."""
    import re
    nb = json.loads((ROOT / "notebooks" / "backup" / "01_train_2d_ippo.ipynb").read_text(encoding="utf-8"))
    values = []
    for cell in nb["cells"]:
        if cell["cell_type"] == "code":
            values += re.findall(r"^SCALE_PRESET\s*=\s*(None|'[^']*'|\"[^\"]*\")", "".join(cell["source"]), flags=re.M)
    assert len(values) == 1, values
    assert values[0] == "None" or values[0].strip("'\"") in SCALE_PRESETS


def test_summary_and_to_dict_are_serialisable():
    s = TrainSettings(num_agents=16, map_tiles=(5, 5), obs_mode="local", reward_overrides={"step_penalty": -0.05})
    text = s.summary()
    assert "agent_016" in text and "246x146" in text and "local (window 33)" in text and "GiB" in text
    assert json.loads(json.dumps(s.to_dict()))["map_tiles"] == [5, 5]
