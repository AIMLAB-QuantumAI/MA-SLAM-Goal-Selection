"""Closed-loop tests of the whole stack through ``KinematicExecutor`` (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 6).

Every combination of the 6 global planners x 4 local planners x 10 controllers (240; CBS goes through ``plan()``, i.e. its
single-agent A*, plus one test that feeds ``plan_multi`` paths) runs in a short scenario on a small map with a wall and a gap.
The robots must reach their goals, never touch a wall (no ``wall_hit``, no micro-step ends in an occupied cell, the body disc
overlaps a wall cell by no more than the CBF's documented corner effect) and, with the CBF on, never come within contact
distance of each other (checked at every micro-step, not only at the end of a decision).

The test does not trust the configuration names: it checks that the instantiated components are the classes of the registry
table (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 1) and that every layer of the pipeline was actually called by the executor. A run is a sequence of
decisions of 5 micro-steps, each executed as five one-micro-step ``run`` calls (the results are identical to one call of five
steps, see test_execution) so that the checks see every micro-step.

The matrix uses 2 robots (1 for TEB, whose optimiser is the slow component: 5 ms per robot and micro-step); the per-layer
tests use 3 robots (2 for TEB, MPC, GP and diffusion) on the same map. The whole matrix takes about 25 s.
"""
from __future__ import annotations

import itertools
import math

import numpy as np
import pytest

from planners import available_global_planners, available_local_planners
from controllers import available_controllers
from planners.global_planners import CBSPlanner
from planners.types import Costmap
from sim2d.execution import ExecutionConfig, KinematicExecutor

R = 0.35
CONTACT = 2 * R
GOAL_TOL = 0.5          # the goal cell: rounding the final position gives the goal cell
MICRO_STEPS = 5
# the CBF models a wall cell as a disc of radius 0.5, so a robot passing a cell corner diagonally can overlap the square by
# sqrt(2)/2 - static_radius - margin (0.057 cells, safety/cbf.py); 0.02 is the tolerance of the measurement
CORNER_OVERLAP = math.sqrt(2.0) / 2.0 - 0.5 - 0.15 + 0.02

# class names of the registry table in docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 1
GLOBAL_CLASSES = {"astar": "AStarPlanner", "dijkstra": "DijkstraPlanner", "rrt": "RRTPlanner", "rrt_star": "RRTStarPlanner",
                  "cbs": "CBSPlanner", "flow_field": "FlowFieldPlanner"}
LOCAL_CLASSES = {"dwa": "DWAPlanner", "teb": "TEBPlanner", "apf": "APFPlanner", "orca": "ORCAPlanner"}
CONTROLLER_CLASSES = {"pid": "PIDController", "lqr": "LQRController", "smc": "SMCController", "mrac": "MRACController",
                      "mpc": "MPCController", "wbc": "WBCController", "dob": "DOBController", "drl": "DRLController",
                      "gp": "GPController", "diffusion": "DiffusionPolicyController"}


def scenario_map() -> np.ndarray:
    """22 x 14 arena: a wall at x = 10 with a 4-cell gap (rows 9..12) and a 2 x 2 block."""
    gt = np.zeros((14, 22), dtype=np.int8)
    gt[0, :] = gt[-1, :] = -1
    gt[:, 0] = gt[:, -1] = -1
    gt[1:9, 10] = -1
    gt[5:7, 15:17] = -1
    return gt


STARTS = np.array([[2, 3], [2, 11], [4, 7]], dtype=np.int32)
GOALS = np.array([[19, 11], [19, 3], [18, 8]], dtype=np.int32)


def closest_pair(p0: np.ndarray, p1: np.ndarray) -> float:
    """Smallest centre distance of any pair during a micro-step (both robots move on straight lines from p0 to p1)."""
    r0 = p0[:, None, :] - p0[None, :, :]
    d = (p1[:, None, :] - p1[None, :, :]) - r0
    dd = (d * d).sum(axis=2)
    t = np.where(dd > 1e-18, -(r0 * d).sum(axis=2) / np.maximum(dd, 1e-18), 0.0).clip(0.0, 1.0)
    dist = np.linalg.norm(r0 + t[:, :, None] * d, axis=2)
    np.fill_diagonal(dist, np.inf)
    return float(dist.min())


def wall_clearance(pos: np.ndarray, gt: np.ndarray) -> float:
    """Smallest distance from a robot centre to a blocked cell (the unit square around the cell centre) minus the body
    radius; negative when the disc of a robot overlaps a wall cell."""
    blocked = np.argwhere(gt == -1)[:, ::-1].astype(float)               # (x, y) cell centres
    best = np.inf
    for p in pos:
        dx = np.maximum(np.abs(blocked[:, 0] - p[0]) - 0.5, 0.0)
        dy = np.maximum(np.abs(blocked[:, 1] - p[1]) - 0.5, 0.0)
        best = min(best, float(np.hypot(dx, dy).min()))
    return best - R


def instrument(ex: KinematicExecutor) -> dict:
    """Count the calls the executor makes into each layer (the wrappers forward everything)."""
    calls = {"global": 0, "local": 0, "safety": 0, "controller": 0}

    def wrap(layer, obj, names):
        for name in names:
            if obj is not None and hasattr(obj, name):
                orig = getattr(obj, name)

                def counted(*args, _orig=orig, _layer=layer, **kwargs):
                    calls[_layer] += 1
                    return _orig(*args, **kwargs)

                setattr(obj, name, counted)

    wrap("global", ex.global_planner, ("plan_batch",))
    wrap("local", ex.local_planner, ("compute_velocity_arrays", "compute_velocity_batch"))
    wrap("safety", ex.safety, ("filter_arrays", "filter_batch"))
    wrap("controller", ex.controller, ("step",))
    return calls


def assert_stack(ex: KinematicExecutor, g: str, l: str, c: str) -> None:
    """The configured names really are what was built (registry classes of docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 1)."""
    assert type(ex.global_planner).__name__ == GLOBAL_CLASSES[g] and ex.global_planner.name == g
    assert type(ex.local_planner).__name__ == LOCAL_CLASSES[l] and ex.local_planner.name == l
    assert type(ex.controller).__name__ == CONTROLLER_CLASSES[c] and ex.controller.name == c
    assert type(ex.safety).__name__ == "CBFSafetyFilter" and ex.safety.name == "cbf"


def run_closed_loop(n_agents=3, max_decisions=45, paths=None, global_planner="astar", local_planner="orca",
                    controller="pid", **cfg):
    """Plan once, execute decisions of 5 micro-steps until every robot is within ``GOAL_TOL`` of its goal and slow."""
    gt = scenario_map()
    ex = KinematicExecutor(ExecutionConfig(global_planner=global_planner, local_planner=local_planner,
                                           controller=controller, **cfg), n_agents, gt)
    assert_stack(ex, global_planner, local_planner, controller)
    calls = instrument(ex)
    ex.reset(STARTS[:n_agents])
    goals = GOALS[:n_agents]
    planned = paths is None
    if planned:
        paths = ex.plan(goals, (gt != -1).astype(np.int8), 1)
    assert all(p.success for p in paths), [p.info for p in paths]
    status = np.zeros(n_agents, dtype=np.int8)
    closest, clearance = np.inf, np.inf
    walls = 0
    decisions = 0
    settled = False
    for decisions in range(1, max_decisions + 1):
        for _ in range(MICRO_STEPS):
            p0 = ex.positions
            res = ex.run(paths, 1, status)
            assert np.isfinite(res.positions).all() and np.isfinite(res.twists).all()
            assert not (gt[res.cell_trace[..., 1], res.cell_trace[..., 0]] == -1).any()      # no micro-step inside a wall
            walls += int(res.wall_hit.sum())
            clearance = min(clearance, wall_clearance(res.positions, gt))
            if n_agents > 1:
                closest = min(closest, closest_pair(p0, res.positions))
        err = np.linalg.norm(res.positions - goals, axis=1)
        if (err < GOAL_TOL).all() and (np.linalg.norm(res.twists[:, :2], axis=1) < 0.3).all():
            settled = True
            break
    final_err = np.linalg.norm(ex.positions - goals, axis=1)
    return dict(err=final_err, walls=walls, closest=closest, clearance=clearance, decisions=decisions, settled=settled,
                ex=ex, calls=calls, planned=planned)


def assert_success(out, n_agents):
    assert out["settled"], out["err"]                # everyone is at the goal and (nearly) at rest before the horizon ends
    assert (out["err"] < GOAL_TOL).all(), out["err"]
    assert out["walls"] == 0
    assert out["clearance"] >= -CORNER_OVERLAP, out["clearance"]          # the body disc stays out of the walls
    if n_agents > 1:
        assert out["closest"] >= CONTACT, out["closest"]
    calls = out["calls"]                             # every layer of the pipeline did work
    assert calls["local"] > 0 and calls["safety"] > 0 and calls["controller"] > 0, calls
    assert calls["global"] > 0 or not out["planned"], calls


# ------------------------------------------------------------------------------------------------ per layer
def test_registries_are_covered():
    assert set(available_global_planners()) == set(GLOBAL_CLASSES) == {"astar", "dijkstra", "rrt", "rrt_star", "cbs", "flow_field"}
    assert set(available_local_planners()) == set(LOCAL_CLASSES) == {"dwa", "teb", "apf", "orca"}
    assert set(available_controllers()) == set(CONTROLLER_CLASSES)
    assert len(available_controllers()) == 10


def test_a_wrongly_built_stack_would_be_noticed():
    """The identity check itself works: a stack whose components differ from the configuration fails ``assert_stack``."""
    ex = KinematicExecutor(ExecutionConfig(controller="lqr"), 2, scenario_map())
    assert_stack(ex, "astar", "orca", "lqr")
    for wrong in (("dijkstra", "orca", "lqr"), ("astar", "dwa", "lqr"), ("astar", "orca", "pid")):
        with pytest.raises(AssertionError):
            assert_stack(ex, *wrong)
    unfiltered = KinematicExecutor(ExecutionConfig(safety_filter=None), 2, scenario_map())
    with pytest.raises(AssertionError):                # the integration runs always have the CBF on
        assert_stack(unfiltered, "astar", "orca", "pid")


@pytest.mark.parametrize("name", ["astar", "dijkstra", "rrt", "rrt_star", "cbs", "flow_field"])
def test_every_global_planner_reaches_the_goals(name):
    kwargs = {"max_iter": 4000} if name.startswith("rrt") else {}
    out = run_closed_loop(3, global_planner=name, global_planner_kwargs=kwargs)
    assert_success(out, 3)
    print(f"{name}: decisions {out['decisions']}, closest {out['closest']:.3f}, err {out['err'].max():.3f}")


@pytest.mark.parametrize("name", ["dwa", "teb", "apf", "orca"])
def test_every_local_planner_reaches_the_goals(name):
    n = 2 if name == "teb" else 3
    out = run_closed_loop(n, local_planner=name)
    assert_success(out, n)
    print(f"{name}: decisions {out['decisions']}, closest {out['closest']:.3f}, err {out['err'].max():.3f}")


@pytest.mark.parametrize("name", ["pid", "lqr", "smc", "mrac", "mpc", "wbc", "dob", "drl", "gp", "diffusion"])
def test_every_controller_reaches_the_goals(name):
    n = 2 if name in ("mpc", "gp", "diffusion") else 3
    out = run_closed_loop(n, controller=name)
    assert_success(out, n)
    print(f"{name}: decisions {out['decisions']}, closest {out['closest']:.3f}, err {out['err'].max():.3f}")


def test_cbs_joint_paths_are_executed():
    """``plan_multi`` returns time-indexed cell paths (conflict-free on the grid); the executor follows them."""
    gt = scenario_map()
    cm = Costmap.from_grid(gt != -1)
    paths = CBSPlanner(max_time=5.0).plan_multi(STARTS[:2], GOALS[:2], cm)
    assert paths is not None
    out = run_closed_loop(2, paths=paths, global_planner="cbs")
    assert_success(out, 2)
    assert out["calls"]["global"] == 0                # the joint paths came from plan_multi, not from the executor's plan()


BLIND = dict(max_neighbors=0, max_static=0)        # ORCA that sees nothing: the commands go straight, the CBF is the only guard


@pytest.mark.parametrize("controller", sorted(CONTROLLER_CLASSES))
def test_the_cbf_separates_a_head_on_pair_with_every_controller(controller):
    """Two robots exchange sides through the wall gap on the same row with commands that ignore each other. Without the
    filter they drive through each other (measured closest 0.05 to 0.06); with it every controller keeps them apart (closest
    1.2 to 1.3), the filter really acts (it modifies the command in about 25 micro-steps) and both robots still arrive.
    The plant lags a command flip, so this is where a controller that overshoots would break the barrier."""
    gt = scenario_map()
    grid = (gt != -1).astype(np.int8)
    starts = np.array([[4, 10], [18, 10]], dtype=np.int32)
    goals = np.array([[18, 10], [4, 10]], dtype=np.int32)

    def run(safety):
        ex = KinematicExecutor(ExecutionConfig(controller=controller, safety_filter=safety, local_planner_kwargs=BLIND), 2, gt)
        ex.reset(starts)
        paths = ex.plan(goals, grid, 1)
        closest, walls, modified = np.inf, 0, 0.0
        for _ in range(160):
            p0 = ex.positions
            res = ex.run(paths, 1, np.zeros(2, dtype=np.int8))
            closest = min(closest, closest_pair(p0, ex.positions))
            walls += int(res.wall_hit.sum())
            modified += float(res.safety_modified_frac.sum())
        return closest, walls, modified, np.linalg.norm(ex.positions - goals, axis=1)

    closest, walls, modified, err = run("cbf")
    bare, _, unmodified, _ = run(None)
    print(f"{controller}: closest {closest:.3f} with the CBF, {bare:.3f} without; filter active in {modified:.0f} micro-steps")
    assert bare < CONTACT and unmodified == 0.0        # the scenario is a real conflict
    assert closest >= CONTACT and walls == 0 and modified >= 5.0
    assert (err < GOAL_TOL).all(), err


# ------------------------------------------------------------------------------------------------ the full matrix
MATRIX = list(itertools.product(sorted(GLOBAL_CLASSES), sorted(LOCAL_CLASSES), sorted(CONTROLLER_CLASSES)))


def test_the_matrix_is_the_whole_product():
    assert len(MATRIX) == 6 * 4 * 10 == 240 and len(set(MATRIX)) == 240


@pytest.mark.parametrize("g,l,c", MATRIX, ids=["-".join(m) for m in MATRIX])
def test_matrix(g, l, c):
    """One short closed-loop run per combination of the 6 x 4 x 10 registry."""
    n = 1 if l == "teb" else 2
    kwargs = {"max_iter": 4000} if g.startswith("rrt") else {}
    out = run_closed_loop(n, global_planner=g, local_planner=l, controller=c, global_planner_kwargs=kwargs)
    assert_success(out, n)
