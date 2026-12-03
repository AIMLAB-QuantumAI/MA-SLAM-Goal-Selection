"""Contract tests for the shared types, registries and the plant (the parts every implementation builds on)."""
import importlib

import numpy as np
import pytest

import controllers
import planners
import safety
from controllers.plant import NOMINAL_PLANT, PlanarBody, PlantParams, clip_control, clip_twist
from planners.types import Costmap, Obstacles, Path, RobotLimits, as_point, snap_to_cell


def test_global_keyword_directory_is_importable_through_alias():
    with pytest.raises(SyntaxError):
        compile("import planners.global", "<t>", "exec")
    assert planners.global_planners is importlib.import_module("planners.global")
    from planners.global_planners import BaseGlobalPlanner
    assert BaseGlobalPlanner.__name__ == "BaseGlobalPlanner"


def test_costmap_from_grid_and_versioning():
    free = np.ones((4, 6), dtype=bool)
    free[1, 2] = False
    cm = Costmap.from_grid(free, blocked_extra=np.eye(4, 6, dtype=bool))
    assert (cm.height, cm.width) == (4, 6)
    assert cm.is_free(3, 3) is False and cm.is_free(2, 1) is False and cm.is_free(5, 0) is True
    assert not cm.is_free(-1, 0) and not cm.is_free(6, 0)
    assert cm.cost.dtype == np.float32
    with pytest.raises(ValueError):
        Costmap(cost=np.zeros(5))


def test_path_and_obstacles_normalise_shapes():
    p = Path(points=[[0, 0], [3, 4]])
    assert len(p) == 2 and p.length() == pytest.approx(5.0)
    f = Path.failure(start=(1, 2), reason="blocked")
    assert not f.success and f.info["reason"] == "blocked" and len(f) == 1 and f.cost == float("inf")
    o = Obstacles()
    assert o.points.shape == (0, 2) and o.agents.shape == (0, 6)


def test_point_helpers():
    assert as_point((1, 2, 3)).tolist() == [1.0, 2.0]
    assert snap_to_cell((2.49, 3.5)) == (2, 4)
    with pytest.raises(ValueError):
        as_point([1])


@pytest.mark.parametrize("name", planners.available_global_planners() + planners.available_local_planners())
def test_planner_registry_names_resolve_to_documented_modules(name):
    getter = planners.get_global_planner if name in planners.available_global_planners() else planners.get_local_planner
    try:
        obj = getter(name)
    except ModuleNotFoundError as exc:  # not implemented yet is acceptable for the skeleton, anything else is not
        assert exc.name and exc.name.startswith("planners."), exc
        pytest.skip(f"{name} not implemented yet")
    assert obj.name == name or hasattr(obj, "name")


def test_registry_reports_unknown_names():
    for getter in (planners.get_global_planner, planners.get_local_planner, controllers.get_controller, safety.get_safety_filter):
        with pytest.raises(KeyError, match="available"):
            getter("does_not_exist")


def test_expected_registry_contents():
    assert planners.available_global_planners() == ["astar", "cbs", "dijkstra", "flow_field", "rrt", "rrt_star"]
    assert planners.available_local_planners() == ["apf", "dwa", "orca", "teb"]
    assert len(controllers.available_controllers()) == 10
    assert safety.available_safety_filters() == ["cbf"]


def test_clip_helpers_limit_norm_and_yaw():
    lim = RobotLimits(v_max=2.0, w_max=1.0, a_max=3.0, alpha_max=4.0)
    u = clip_control(np.array([[30.0, 40.0, 100.0], [0.3, 0.4, -100.0]]), lim)
    assert np.linalg.norm(u[0, :2]) == pytest.approx(3.0) and u[0, 2] == 4.0
    assert u[1, :2].tolist() == pytest.approx([0.3, 0.4]) and u[1, 2] == -4.0
    t = clip_twist(np.array([6.0, 8.0, 5.0]), lim)
    assert np.linalg.norm(t[:2]) == pytest.approx(2.0) and t[2] == 1.0


def test_plant_integrates_nominal_and_degraded_dynamics():
    body = PlanarBody(params=PlantParams(gain=(1, 1, 1), damping=(0, 0, 0)), limits=RobotLimits(a_max=10.0))
    for _ in range(4):
        body.step([1.0, 0.0, 0.0], 0.25)
    assert body.twist.tolist() == pytest.approx([1.0, 0.0, 0.0])
    weak = PlanarBody(batch=2, params=PlantParams(gain=(0.5, 0.5, 0.5), damping=(0, 0, 0)))
    weak.step(np.array([[2.0, 0, 0], [0, 2.0, 0]]), 1.0)
    assert weak.twist.shape == (2, 3) and weak.twist[0, 0] == pytest.approx(1.0) and weak.twist[1, 1] == pytest.approx(1.0)


def test_nominal_plant_is_the_documented_default():
    assert NOMINAL_PLANT.gain == (1.0, 1.0, 1.0) and NOMINAL_PLANT.damping == (0.3, 0.3, 0.3)
