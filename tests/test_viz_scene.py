"""scripts/viz_scene.py: map loading, agent placement plots (distinct colours + numbers), planner and controller previews."""
import inspect
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no window: the figures are only inspected

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import controllers  # noqa: E402
import planners  # noqa: E402
import safety  # noqa: E402
import viz_scene as viz  # noqa: E402
from nb_settings import TrainSettings  # noqa: E402
from sim2d import maps  # noqa: E402


@pytest.fixture(autouse=True)
def _close_figures():
    yield
    plt.close("all")


def _pairwise_min_distance(colors):
    a = np.asarray(colors, dtype=float)
    d = np.linalg.norm(a[:, None, :] - a[None, :, :], axis=-1)
    d[np.arange(len(a)), np.arange(len(a))] = np.inf
    return float(d.min())


# ---- agent colours ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("n", [1, 4, 10, 11, 20, 21, 64, 128])
def test_agent_colors_are_unique(n):
    colors = viz.agent_colors(n)
    assert len(colors) == n
    assert len({tuple(round(c, 6) for c in col) for col in colors}) == n
    assert all(len(col) == 3 and all(0.0 <= c <= 1.0 for c in col) for col in colors)


def test_agent_colors_are_visibly_different_for_small_and_large_fleets():
    assert _pairwise_min_distance(viz.agent_colors(10)) > 0.2
    assert _pairwise_min_distance(viz.agent_colors(11)) > 0.2
    assert _pairwise_min_distance(viz.agent_colors(20)) > 0.2
    assert _pairwise_min_distance(viz.agent_colors(128)) > 0.04


def test_agent_colors_reject_zero():
    with pytest.raises(ValueError):
        viz.agent_colors(0)


@pytest.mark.skipif(viz.KOREAN_FONT is None, reason="no Korean-capable font installed")
def test_korean_titles_render_without_missing_glyph_warnings():
    import warnings

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fig, _ = viz.plot_map(viz.load_map((5, 5)))
        fig.canvas.draw()  # glyph lookup happens when the figure is rendered
        fig2, _ = viz.plot_agents(_fake_agent_scene(5))
        fig2.canvas.draw()
    assert not [w for w in caught if "missing from font" in str(w.message)]
    assert viz.KOREAN_FONT in matplotlib.rcParams["font.family"]


# ---- map loading ---------------------------------------------------------------------------------------------------
def test_load_map_single_tile_is_the_base_tile():
    scene = viz.load_map((1, 1))
    assert np.array_equal(scene.gt_map, maps.build_base_tile())
    assert not scene.door_cells.any() and scene.tiles == (1, 1)
    assert scene.summary["연결 성분 수(1이면 모든 자유 셀이 서로 갈 수 있음)"] == 1


def test_load_map_5x5_is_connected_with_doors_and_outer_wall():
    scene = viz.load_map((5, 5), seed=3)
    assert scene.gt_map.shape == (146, 246)
    assert scene.summary["연결 성분 수(1이면 모든 자유 셀이 서로 갈 수 있음)"] == 1
    assert scene.summary["외곽벽 이상 없음"] is True
    assert scene.door_cells.any() and not (scene.gt_map[scene.door_cells] == viz.OCCUPIED).any()
    assert scene.summary["세로 벽 하나당 통로 수(최소/최대)"] == (2, 2)     # 세로 벽(좌우 타일 사이)마다 통로 2개
    assert scene.summary["가로 벽 하나당 통로 수(최소/최대)"] == (3, 3)     # 가로 벽(위아래 타일 사이)마다 통로 3개


def test_load_map_accepts_settings_and_is_reproducible_per_seed():
    settings = TrainSettings(map_tiles=(3, 2))
    a, b = viz.load_map(settings, seed=1), viz.load_map(settings, seed=1)
    assert a.gt_map.shape == (59, 148) and np.array_equal(a.gt_map, b.gt_map)
    flipped = viz.load_map(settings, seed=1, map_config={"tile_transform": "flip"})
    assert not np.array_equal(a.gt_map, flipped.gt_map)


@pytest.mark.parametrize("bad", [(0, 1), (1,), (2, -1)])
def test_load_map_rejects_bad_tiles(bad):
    with pytest.raises(ValueError):
        viz.load_map(bad)


def test_plot_map_draws_one_image_with_title_and_tile_grid():
    scene = viz.load_map((5, 5))
    fig, ax = viz.plot_map(scene)
    assert len(ax.images) == 1 and "246x146" in ax.get_title()
    assert len(ax.lines) == 0                      # by default no dotted tile lines: doors look like free space
    assert 2 not in set(ax.images[0].get_array().ravel().tolist())     # and no orange door cells
    fig2, ax2 = viz.plot_map(scene, show_tile_grid=True, show_doors=True)
    assert len(ax2.lines) == (5 - 1) + (5 - 1)     # one dotted line per interior tile boundary
    assert 2 in set(ax2.images[0].get_array().ravel().tolist())        # doors highlighted on request


# ---- agent scenes --------------------------------------------------------------------------------------------------
def _fake_agent_scene(n, tiles=(5, 5), seed=0, statuses=None):
    """An AgentScene without an environment: random free cells, so the plotting code is tested on its own."""
    gt = viz.load_map(tiles).gt_map
    rng = np.random.default_rng(seed)
    ys, xs = np.nonzero(gt != viz.OCCUPIED)
    idx = rng.choice(len(xs), n, replace=False)
    positions = np.stack([xs[idx], ys[idx]], axis=1).astype(np.int32)
    return viz.AgentScene(env=None, positions=positions, agent_ids=[f"agent_{i + 1:03d}" for i in range(n)], colors=viz.agent_colors(n),
                          statuses=np.zeros(n, dtype=np.int8) if statuses is None else np.asarray(statuses, dtype=np.int8),
                          gt_map=gt, known_map=np.zeros_like(gt), seed=seed, tiles=tiles)


@pytest.mark.parametrize("n", [1, 6, 16, 17, 128])
def test_plot_agents_shows_every_number_with_its_own_colour(n):
    scene = _fake_agent_scene(n)
    fig, ax = viz.plot_agents(scene)
    numbers = [t.get_text() for t in ax.texts]
    assert sorted(numbers, key=int) == [str(i) for i in range(1, n + 1)]  # numbers 1..N, each exactly once
    faces = [tuple(np.round(p.get_facecolor()[:3], 6)) for p in ax.patches if p.get_zorder() == 5]
    assert len(faces) == n and len(set(faces)) == n  # one circle per agent, all colours different
    assert (ax.get_legend() is not None) == (n <= 16)  # full ids in a legend only for small fleets
    # every circle sits exactly on its agent
    centres = {tuple(p.center) for p in ax.patches if p.get_zorder() == 5}
    assert centres == {(float(x), float(y)) for x, y in scene.positions}


def test_plot_agents_text_colour_is_readable_on_each_circle():
    scene = _fake_agent_scene(30)
    _, ax = viz.plot_agents(scene)
    for text in ax.texts:
        i = int(text.get_text()) - 1
        lum = 0.299 * scene.colors[i][0] + 0.587 * scene.colors[i][1] + 0.114 * scene.colors[i][2]
        assert text.get_color() == ("black" if lum > 0.55 else "white")


def test_plot_agents_zoom_hides_outside_agents_and_show_ids_off():
    scene = _fake_agent_scene(40)
    x0, x1, y0, y1 = 0, 60, 0, 40
    inside = [(int(x), int(y)) for x, y in scene.positions if x0 <= x <= x1 and y0 <= y <= y1]
    _, ax = viz.plot_agents(scene, zoom=(x0, x1, y0, y1))
    assert len(ax.texts) == len(inside)
    _, ax2 = viz.plot_agents(scene, show_ids=False)
    assert len(ax2.texts) == 0


def test_plot_agents_marks_faulty_agents_and_known_area():
    scene = _fake_agent_scene(4, statuses=[0, 1, 2, 0])
    scene.known_map[10:20, 10:20] = 1
    fig, ax = viz.plot_agents(scene, show_known=True)
    red_rects = [p for p in ax.patches if p.get_zorder() == 6]
    red_lines = [ln for ln in ax.lines if ln.get_zorder() == 6]
    assert len(red_rects) == 1 and len(red_lines) == 2  # actuator failure -> square, shutdown -> X (two strokes)
    canvas = ax.images[0].get_array()
    assert (canvas == 3).any()  # known free area is drawn


def test_agent_table_lists_ids_positions_and_colours():
    scene = _fake_agent_scene(3)
    text = viz.agent_table(scene)
    for i in range(3):
        assert f"agent_{i + 1:03d}" in text
    assert text.count("#") == 3
    big = viz.agent_table(_fake_agent_scene(128), limit=5)
    assert "agent_128" in big and "중간 생략" in big and "agent_007" not in big


# ---- settings -> environment arguments -----------------------------------------------------------------------------
def test_env_kwargs_passes_only_non_default_choices():
    assert viz.env_kwargs(TrainSettings()) == {"num_agents": 4, "spawn_mode": "random"}
    big = viz.env_kwargs(TrainSettings.from_preset("large_16", seed=1))
    assert big["map_tiles"] == (5, 5) and big["obs_mode"] == "local" and big["local_window"] == 33
    assert big["neighbor_obs"] == "knn" and big["aux_obs"] is True and big["num_agents"] == 16 and "knn_k" not in big


_ENV_HAS_TILES = "map_tiles" in inspect.signature(__import__("env").MultiAgentExplorationEnv).parameters


def test_load_agents_default_settings():
    settings = TrainSettings(num_agents=4)
    scene = viz.load_agents(settings, seed=5)
    assert scene.positions.shape == (4, 2) and len(scene.agent_ids) == 4 and len(scene.colors) == 4
    assert scene.agent_ids[0] == "agent_001" and scene.agent_ids[-1] == "agent_004"
    assert len({tuple(p) for p in scene.positions}) == 4  # distinct start cells
    assert all(scene.gt_map[y, x] != viz.OCCUPIED for x, y in scene.positions)
    again = viz.load_agents(settings, seed=5)
    assert np.array_equal(scene.positions, again.positions)  # same seed -> same placement
    other = viz.load_agents(settings, seed=6)
    assert not np.array_equal(scene.positions, other.positions)


@pytest.mark.skipif(not _ENV_HAS_TILES, reason="env.py does not support map_tiles yet")
@pytest.mark.parametrize("n", [1, 16, 128])
def test_load_agents_large_map(n):
    settings = TrainSettings.from_preset("large_16", num_agents=n)
    scene = viz.load_agents(settings, seed=0)
    assert scene.gt_map.shape == (146, 246) and scene.positions.shape == (n, 2)
    assert len({tuple(p) for p in scene.positions}) == n
    assert scene.agent_ids[-1] == f"agent_{n:03d}"
    fig, ax = viz.plot_agents(scene)
    assert len(ax.texts) == n


# ---- algorithm guide and previews ----------------------------------------------------------------------------------
def test_algorithm_guide_lists_exactly_the_registered_names():
    groups = list(viz.ALGORITHM_GUIDE.values())
    assert sorted(groups[0]) == planners.available_global_planners()
    assert sorted(groups[1]) == planners.available_local_planners()
    assert sorted(groups[2]) == safety.available_safety_filters()
    assert sorted(groups[3]) == controllers.available_controllers()


def test_print_algorithm_guide_prints_every_name(capsys):
    viz.print_algorithm_guide()
    out = capsys.readouterr().out
    for group in viz.ALGORITHM_GUIDE.values():
        for name in group:
            assert name in out


@pytest.mark.parametrize("name", ["astar", "dijkstra", "flow_field", "rrt", "rrt_star", "cbs"])
def test_preview_global_planner_finds_a_path_on_the_base_map(name):
    gt = viz.load_map((1, 1)).gt_map
    kwargs = {"max_iter": 8000} if name.startswith("rrt") else None
    fig, ax, path = viz.preview_global_planner(name, gt, start=(2, 2), goal=(47, 27), planner_kwargs=kwargs)
    assert path.success and len(path) >= 2
    assert np.allclose(path.points[0], (2, 2)) and np.allclose(path.points[-1], (47, 27), atol=1.5)
    assert len(ax.lines) >= 1 and name in ax.get_title()
    if name in ("astar", "dijkstra", "flow_field", "cbs"):  # grid planners: every cell of the path is free
        cells = np.rint(path.points).astype(int)
        assert (gt[cells[:, 1], cells[:, 0]] != viz.OCCUPIED).all()


def test_preview_global_planner_default_goal_is_far_and_reachable():
    gt = viz.load_map((1, 1)).gt_map
    _, _, path = viz.preview_global_planner("astar", gt)
    assert path.success and path.length() > 40


def test_preview_global_planner_reports_a_blocked_goal_without_raising():
    gt = viz.load_map((1, 1)).gt_map
    wall = tuple(int(v) for v in np.argwhere(gt == viz.OCCUPIED)[0][::-1])
    _, ax, path = viz.preview_global_planner("astar", gt, start=(2, 2), goal=wall)
    assert not path.success and "failed" in ax.get_title()


def test_preview_global_planner_unknown_name_is_a_clear_error():
    with pytest.raises(KeyError, match="available"):
        viz.preview_global_planner("nope", viz.load_map((1, 1)).gt_map)


@pytest.mark.parametrize("name", controllers.available_controllers())
def test_preview_controller_tracks_the_target_on_the_nominal_plant(name):
    fig, axes, summary = viz.preview_controller(name, target=(1.0, 0.0, 0.5), duration=3.0)
    assert len(axes) == 3 and set(summary) >= {"최종 오차", "정착 시간(오차<0.05, 초)", "최대 제어 입력"}
    assert np.isfinite(summary["최종 오차"]) and summary["최종 오차"] < 0.15, (name, summary)


def test_preview_controller_settling_time_handles_overshoot():
    # PID overshoots (the error crosses zero, grows again, then decays): the settling time must still be found.
    _, _, s = viz.preview_controller("pid", target=(1.0, 0.0, 0.5), duration=3.0, dt=0.05)
    settle = s["정착 시간(오차<0.05, 초)"]
    assert settle is not None and 0.5 < settle < 3.0
    # a run that is too short to settle reports None instead of a bogus time
    _, _, short = viz.preview_controller("pid", target=(1.0, 0.0, 0.5), duration=0.3, dt=0.05)
    assert short["정착 시간(오차<0.05, 초)"] is None


def test_preview_controller_model_mismatch_and_disturbance_are_accepted():
    _, _, weak = viz.preview_controller("mrac", plant_gain=0.5, duration=4.0)
    _, _, pushed = viz.preview_controller("dob", disturbance=(0.5, -0.3, 0.0), duration=4.0)
    _, _, plain = viz.preview_controller("pid", disturbance=(0.5, -0.3, 0.0), duration=4.0)
    assert np.isfinite(weak["최종 오차"]) and pushed["최종 오차"] <= plain["최종 오차"] + 1e-6


def test_preview_controller_unknown_name_is_a_clear_error():
    with pytest.raises(KeyError, match="available"):
        viz.preview_controller("nope")
