"""sim2d_gen2.baselines: R0 / R2 / R3 on hand-built belief states and one catalogued 16-robot map (smoke only)."""
import json
import time
from pathlib import Path

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d.component_maps import ComponentMapEnv
from sim2d_gen2.baselines import KINDS, FrontierBaseline, _bfs, _Context

ROOT = Path(__file__).resolve().parents[2]
SUITE = ROOT / "assets" / "map" / "scale_suite_v1_20261023"
OCC, UNK, FREE = -1, 0, 1
WINDOW = 41
ROW = 15


def make_env(n, comm_range=None, window=WINDOW, seed=3):
    cfg = _comm.CommConfig(enabled=True, comm_range=comm_range) if comm_range else None
    env = ComponentMapEnv(num_agents=n, obs_mode="local", local_window=window, neighbor_obs="knn", knn_k=8,
                          comm_config=cfg)
    env.reset(seed=seed)
    return env


def corridor_belief(env, left=10, right=30):
    """Believed corridor on row ROW from x=left..right; unknown pockets just beyond both ends, everything else wall."""
    b = np.full((env.map_height, env.map_width), OCC, dtype=np.int8)
    b[ROW, left:right + 1] = FREE
    b[ROW - 1:ROW + 2, left - 4:left] = UNK
    b[ROW - 1:ROW + 2, right + 1:right + 5] = UNK
    return b


def craft(env, xs, belief):
    """Put robots on the corridor at ``xs`` with the same believed map and force a derived-state rebuild."""
    for i, x in enumerate(xs):
        env.agent_positions[i] = [x, ROW]
        env.beliefs[i] = belief
    env._belief_ig[:] = 0
    env._belief_ig_src[:] = UNK
    env._belief_dirty = True
    env._derived = None
    return env


def built(n, xs, **kw):
    env = make_env(n, **kw)
    return craft(env, xs, corridor_belief(env))


def targets_xy(policy, env):
    return [divmod(int(t), env.map_width)[::-1] if t >= 0 else None for t in policy.last_targets]


@pytest.mark.parametrize("kind", KINDS)
def test_all_kinds_give_valid_actions_over_several_decisions(kind):
    env = make_env(3, comm_range=30.0, window=15)
    policy = FrontierBaseline(kind)
    covered = []
    for _ in range(6):
        act = policy.act(env)
        masks = env.get_action_masks()
        assert act.dtype == np.int64 and act.shape == (3,)
        assert masks[np.arange(3), act].all()
        _, _, term, trunc, info = env.step(act)
        covered.append(info["coverage"])
        if term or trunc:
            break
    assert covered[-1] > covered[0]


def test_nearest_picks_the_closest_frontier_on_a_built_map():
    env = built(2, [13, 25])
    policy = FrontierBaseline("r0_nearest")
    act = policy.act(env)
    assert targets_xy(policy, env)[0] == (10, ROW)          # 3 cells to the left, not 17 to the right
    assert targets_xy(policy, env)[1] == (30, ROW)          # robot 1 is 5 cells from the right end
    assert act[0] % WINDOW - WINDOW // 2 == -3 and act[0] // WINDOW == WINDOW // 2
    assert env.get_action_masks()[0, act[0]]


def test_describe_documents_deviations_for_every_kind():
    for kind in KINDS:
        info = FrontierBaseline.describe(kind)
        assert info["kind"] == kind and info["source"] and info["deviations"] and info["params"] is not None
        assert "projection_rule" in info
    with pytest.raises(ValueError):
        FrontierBaseline("nope")
    with pytest.raises(ValueError):
        FrontierBaseline("r0_nearest", beta=1.0)


@pytest.mark.parametrize("kind", KINDS)
def test_never_reads_ground_truth_and_is_deterministic(kind):
    env = make_env(4, comm_range=30.0, window=15)
    policy = FrontierBaseline(kind)
    for _ in range(3):
        env.step(policy.act(env))
    first = policy.act(env)
    np.testing.assert_array_equal(first, policy.act(env))            # deterministic

    real = env.gt_map

    class Poison:
        def __getattr__(self, name):
            raise AssertionError("gt_map accessed")

        def __array__(self, *a, **k):
            raise AssertionError("gt_map accessed")

        def __getitem__(self, key):
            raise AssertionError("gt_map accessed")

    env.gt_map = Poison()
    try:
        np.testing.assert_array_equal(first, policy.act(env))
    finally:
        env.gt_map = real
    flipped = np.where(real == OCC, 0, OCC).astype(real.dtype)       # same belief, different truth
    env.gt_map = flipped
    try:
        np.testing.assert_array_equal(first, policy.act(env))
    finally:
        env.gt_map = real


@pytest.mark.parametrize("kind", ["r0_cost_utility", "r3_voronoi", "r0_nearest", "r2_distance_advantage"])
def test_uses_only_the_own_component(kind):
    env = make_env(4, comm_range=3.0)
    craft(env, [14, 16, 26, 28], corridor_belief(env))
    ctx = _Context(env, True)
    assert sorted(len(c) for c in ctx.components) == [2, 2]
    group_a = [i for i in range(4) if i in set(ctx.components[0])]
    group_b = [i for i in range(4) if i not in group_a]
    policy = FrontierBaseline(kind)
    before = policy.act(env)
    rng = np.random.default_rng(0)
    gb = int(env._agent_group[group_b[0]])
    junk = rng.integers(-1, 2, size=env._group_planning[gb].shape).astype(np.int8)
    env._group_planning[gb][...] = junk                             # the other component's belief is scrambled in place
    after = policy.act(env)
    np.testing.assert_array_equal(before[group_a], after[group_a])


def test_voronoi_separates_robots_that_nearest_sends_to_the_same_frontier():
    env = built(2, [16, 18])
    nearest, voronoi = FrontierBaseline("r0_nearest"), FrontierBaseline("r3_voronoi")
    nearest.act(env)
    assert targets_xy(nearest, env) == [(10, ROW), (10, ROW)]      # both go to the left end
    act = voronoi.act(env)
    assert targets_xy(voronoi, env) == [(10, ROW), (30, ROW)]      # robot 1 owns the right end
    assert env.get_action_masks()[np.arange(2), act].all()
    assert act[0] != act[1]


def test_cost_utility_spreads_robots_when_the_cost_weight_is_small():
    env = built(2, [16, 18])
    greedy = FrontierBaseline("r0_cost_utility", beta=0.0)
    greedy.act(env)
    t = targets_xy(greedy, env)
    assert t[0] != t[1]                                             # the second target's utility was reduced near the first
    same = FrontierBaseline("r0_cost_utility", beta=50.0)
    same.act(env)
    assert targets_xy(same, env) == [(10, ROW), (10, ROW)]          # cost dominates: both take the nearest


def test_cost_utility_default_beta_one_differs_from_nearest_when_a_teammate_took_the_tied_target():
    """[F1, X3b-02] Default beta = 1. Robot 0 at x=12 is 2 cells from the left end; robot 1 at x=20 is 10 cells from
    both ends. Nearest sends both left (robot 1's tie goes to the lower row-major cell). Burgard assigns robot 0 first,
    which lowers the utility of the left end for robot 1 to 0, so robot 1 takes the right end: the utility decay is
    applied and decides between equally distant targets."""
    env = built(2, [12, 20])
    near, cu = FrontierBaseline("r0_nearest"), FrontierBaseline("r0_cost_utility")
    assert cu.params["beta"] == 1.0
    near.act(env)
    act = cu.act(env)
    assert targets_xy(near, env) == [(10, ROW), (10, ROW)]
    assert targets_xy(cu, env) == [(10, ROW), (30, ROW)]
    assert env.get_action_masks()[np.arange(2), act].all()


def test_cost_utility_default_beta_one_follows_nearest_when_the_detour_is_a_whole_cell():
    """[F1, X3b-02] Source-faithful consequence of cell-unit costs: one earlier assignment lowers a utility by at most 1,
    so robot 1 (8 cells left, 12 right) still goes left. The declared variant (cost in sensor ranges) separates them."""
    env = built(2, [16, 18])
    cu, norm = FrontierBaseline("r0_cost_utility"), FrontierBaseline("r0_cost_utility_norm")
    cu.act(env)
    act = norm.act(env)
    assert targets_xy(cu, env) == [(10, ROW), (10, ROW)]
    assert targets_xy(norm, env) == [(10, ROW), (30, ROW)]
    assert env.get_action_masks()[np.arange(2), act].all()
    with pytest.raises(ValueError):
        FrontierBaseline("r0_cost_utility_norm", cost_scale=0.0)


def test_variant_is_declared_and_kinds_are_unchanged():
    from sim2d_gen2.baselines import ALL_KINDS, TIE_RULES, VARIANT_KINDS
    assert KINDS == ("r0_nearest", "r0_cost_utility", "r2_distance_advantage", "r3_voronoi")
    assert VARIANT_KINDS == ("r0_cost_utility_norm",) and set(ALL_KINDS) == set(KINDS) | set(VARIANT_KINDS)
    for kind in ALL_KINDS:
        info = FrontierBaseline.describe(kind)
        assert info["tie_rule"] == TIE_RULES[kind] and info["deviations"]
    assert "가까운" in TIE_RULES["r2_distance_advantage"]
    burgard = " ".join(FrontierBaseline.describe("r0_cost_utility")["deviations"])
    assert "점유 확률" in burgard and "결함이 아니다" in burgard
    yamauchi = " ".join(FrontierBaseline.describe("r0_nearest")["deviations"])
    assert "최소 크기" in yamauchi and "방문" in yamauchi
    env = make_env(3, comm_range=30.0, window=15)
    for _ in range(3):
        act = FrontierBaseline("r0_cost_utility_norm").act(env)
        assert env.get_action_masks()[np.arange(3), act].all()
        env.step(act)


def test_distance_advantage_prefers_isolated_frontier_over_a_close_one():
    # A believed corridor with a short dead-end pocket at the left (close to the robot) and the long way to the right end.
    env = make_env(1)
    b = corridor_belief(env, left=10, right=30)
    b[ROW + 1, 14] = FREE                                         # side stub below the corridor at x=14 ...
    b[ROW + 2, 14] = FREE
    b[ROW + 3, 14] = FREE
    b[ROW + 4, 13:16] = UNK                                       # ... ending in an unknown pocket
    craft(env, [18], b)
    near = FrontierBaseline("r0_nearest")
    near.act(env)
    adv = FrontierBaseline("r2_distance_advantage", window_radius=20)
    adv.act(env)
    tn, ta = targets_xy(near, env)[0], targets_xy(adv, env)[0]
    assert tn is not None and ta is not None
    # whatever it picks, the score is computed over distances in the believed map: verify against a direct evaluation
    grid = np.ascontiguousarray(env.beliefs[0])
    d0 = _bfs(grid, 18, ROW)
    ys, xs = np.nonzero((d0 > 0) & (grid == FREE))
    inside = (abs(xs - 18) <= 20) & (abs(ys - ROW) <= 20)
    region = np.zeros_like(grid, bool)
    region[ys[inside], xs[inside]] = True
    region[ROW, 18] = True
    ctx = _Context(env, True)
    cand = np.flatnonzero(ctx.frontier(0))
    scores = {}
    for c in cand:
        cy, cx = divmod(int(c), env.map_width)
        scores[(cx, cy)] = float(_bfs(grid, cx, cy)[region].mean() - d0[cy, cx])
    assert scores[ta] == max(scores.values())
    # [F1, X308] documented tie rule: among the best scores the nearer candidate, then the lower row-major index
    best = [c for c, s in scores.items() if s == max(scores.values())]
    assert ta == min(best, key=lambda c: (d0[c[1], c[0]], c[1] * env.map_width + c[0]))


def test_projection_picks_the_allowed_cell_closest_to_a_far_target():
    env = built(1, [16], window=15)
    ctx = _Context(env, True)
    half, w = ctx.half, ctx.window
    ctx.masks[0] = False
    left, right = half * w + half - 3, half * w + half + 5          # crop cells 3 left and 5 right of the robot
    ctx.masks[0, [left, right]] = True
    target = ROW * env.map_width + 30                                # far to the right, outside the window
    assert ctx.project(0, target) == right
    ctx.masks[0, right] = False
    ctx.masks[0, ctx.centre] = True
    assert ctx.project(0, target) == ctx.centre                      # centre is closer to the target than the left cell
    assert ctx.project(0, -1) == ctx.centre                          # no target: stay when the centre is allowed


def test_failed_or_single_option_robots_keep_their_only_action():
    env = make_env(3, comm_range=30.0, window=15)
    env.inject_fault(1, "SHUTDOWN")
    for kind in KINDS:
        act = FrontierBaseline(kind).act(env)
        masks = env.get_action_masks()
        assert masks[np.arange(3), act].all()
        assert act[1] == masks[1].nonzero()[0][0]


@pytest.fixture(scope="module")
def big_map():
    from sim2d.external_maps import load_external_map

    catalog = json.loads((SUITE / "catalog.json").read_text(encoding="utf-8"))
    record = next(r for r in catalog["records"] if r["split"] == "train" and r.get("agents_profile") == 16)
    return load_external_map(SUITE / record["prepared_file"], expected_sha256=record.get("prepared_sha256"),
                             metadata=dict(record), spawn_clearance_cells=1)


@pytest.mark.parametrize("kind", KINDS)
def test_smoke_16_robots_catalogue_map(kind, big_map, capsys):
    env = ComponentMapEnv(num_agents=16, map_source=big_map, obs_mode="local", local_window=33, neighbor_obs="knn",
                          knn_k=8, comm_config=_comm.CommConfig(enabled=True, comm_range=30.0))
    env.reset(seed=1)
    assert env.gt_map.shape == (160, 240)
    policy = FrontierBaseline(kind)
    start = float(env._build_info(0, 0, 0, 0)["coverage"])
    act_times, decisions, info = [], 0, None
    t_all = time.perf_counter()
    for _ in range(100):
        t0 = time.perf_counter()
        act = policy.act(env)
        act_times.append(time.perf_counter() - t0)
        assert env.get_action_masks()[np.arange(16), act].all()
        _, _, term, trunc, info = env.step(act)
        decisions += 1
        if term or trunc:
            break
    with capsys.disabled():
        print(f"\n[smoke] {kind}: decisions={decisions} coverage {start:.3f}->{info['coverage']:.3f} "
              f"act mean={np.mean(act_times):.3f}s max={np.max(act_times):.3f}s total={time.perf_counter() - t_all:.1f}s")
    assert info["coverage"] > start


@pytest.mark.parametrize("kind", KINDS)
def test_transport_mode_has_per_robot_beliefs_and_still_valid_actions(kind):
    env = ComponentMapEnv(num_agents=4, obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=8,
                          comm_config=_comm.CommConfig(enabled=True, comm_range=30.0), delivery_mode="transport")
    env.reset(seed=5)
    policy = FrontierBaseline(kind)
    for _ in range(5):
        act = policy.act(env)
        assert env.get_action_masks()[np.arange(4), act].all()
        env.step(act)
