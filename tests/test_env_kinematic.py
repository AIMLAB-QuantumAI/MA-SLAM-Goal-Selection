"""The kinematic execution backend wired into ``MultiAgentExplorationEnv`` (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 5 / docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 7).

What is checked, all through ``env.step``:
- every component of the stack (6 global planners, 4 local planners, the safety filter on and off, 10 controllers) drives the
  environment on the 50x30 map: no NaN, agents on free ground-truth cells, executor and env agree on the cells, coverage
  never drops, ``info["execution"]``; the components that were configured are the ones that were called;
- the default stack on the 246x146 map with 32 and 128 agents (local observations);
- the bookkeeping of ``step`` is shared with the grid backend (same info keys and reward shapes, identical rewards when
  nobody moves) and the kinematic events land in the right terms: travel cost per cell change, progress reward, wall penalty,
  agent contact penalty (both parties), lidar credit of every micro-step cell;
- fault interplay: a SHUTDOWN agent is static for the executor and an obstacle of the planning map, an ACTUATOR_FAILED agent
  keeps sensing, collision breakdown shuts a robot down after a forced head-on contact (and does not when the CBF is on).
  With breakdown on, a decision runs as several executor calls so that the victim stops where the contact left it: it
  drives through nobody, nobody is charged for a contact with it afterwards, and the split does not disturb the physics;
- the planner cache version, determinism per seed, the ``execution_config`` argument.

Scenes are built the way ``test_env_features`` does: ``reset``, then agents are moved and the known map is edited directly
(the env notices both: it compares the state on every use and re-places the executor's robots).
"""
from __future__ import annotations

import warnings
from types import SimpleNamespace

import numba
import numpy as np
import pytest

from env import MultiAgentExplorationEnv, RewardConfig
from planners import available_global_planners, available_local_planners
from controllers import available_controllers
from controllers.plant import PlantParams
from planners.types import RobotLimits
from sim2d import kernels
from sim2d.execution import AgentHits, ExecutionConfig, ExecutionResult
from sim2d.faults import AgentStatus, FaultConfig

UNKNOWN, FREE, OCC = 0, 1, -1
W = 50
ACT, ACT_FAIL, SHUT = int(AgentStatus.ACTIVE), int(AgentStatus.ACTUATOR_FAILED), int(AgentStatus.SHUTDOWN)
EXEC_KEYS = {"backend", "wall_hits", "agent_hits", "shared_cells", "safety_feasible_fraction", "safety_modified_fraction",
             "mean_speed"}
BLIND = {"max_neighbors": 0, "max_static": 0}     # ORCA that sees nothing: straight commands (the filter is the only guard)
V_MAX = 4.0

GLOBALS = ["astar", "dijkstra", "flow_field", "rrt", "rrt_star", "cbs"]
LOCALS = ["dwa", "teb", "apf", "orca"]
CONTROLLERS = ["drl", "gp", "diffusion", "dob", "lqr", "mpc", "mrac", "pid", "smc", "wbc"]


@pytest.fixture(autouse=True, scope="module")
def _few_threads():
    """The kernels are ``prange`` loops; a small pool is steadier on a machine shared with other jobs (the results do not
    depend on the count, ``test_results_do_not_depend_on_the_thread_count`` checks that)."""
    saved = numba.get_num_threads()
    numba.set_num_threads(min(2, saved))
    yield
    numba.set_num_threads(saved)


# ---------------------------------------------------------------------------------------------------------- helpers
def make_env(n=6, mode="map", tiles=(1, 1), **kw):
    kw.setdefault("target_coverage", 2.0)          # never terminate
    kw.setdefault("max_episode_steps", 10_000)
    kw.setdefault("execution_mode", "kinematic")
    if tiles != (1, 1):
        kw.setdefault("local_window", 33)
    return MultiAgentExplorationEnv(num_agents=n, map_tiles=tiles, obs_mode=mode, **kw)


def valid_actions(mask, rng):
    """One uniformly random valid flat action per agent."""
    scores = rng.random(mask.shape)
    scores[~mask] = -1.0
    return scores.argmax(axis=1)


def flat(x, y, width=W):
    return y * width + x


def scene(positions, known=True, seed=0, **kw):
    """Kinematic env after ``reset`` with the agents moved to ``positions``; by default the whole map is known, so every
    reachable cell is a valid goal and there is nothing left to discover (no team term)."""
    positions = np.asarray(positions, dtype=np.int32).reshape(-1, 2)
    kw.setdefault("target_coverage", 2.0)
    env = make_env(len(positions), **kw)
    env.reset(seed=seed)
    env.agent_positions[:] = positions
    if known:
        env.global_map[:] = np.where(env.gt_map == OCC, OCC, FREE)
    env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
    env.visit_counts.fill(0)
    return env


def stay(env):
    return [flat(int(x), int(y), env.action_width) for x, y in env.agent_positions]


def spy_run(env):
    """Record the ``ExecutionResult`` of every executor call (the wrapper forwards everything)."""
    ex = env._executor
    log = []
    orig = ex.run

    def run(*args, **kwargs):
        res = orig(*args, **kwargs)
        log.append(res)
        return res

    ex.run = run
    return log


def merge_runs(log):
    """The executor calls of one decision (a decision with collision breakdown may be several) as one record: the cell of
    every micro-step, and one contact record per pair (its strongest, the first of equals) with the micro-step counted from
    the start of the decision. A pair that overlapped at the start of the decision is a resting contact and left out,
    whatever the later calls say about it."""
    offset, traces, best, resting = 0, [], {}, set()
    for k, res in enumerate(log):
        h = res.agent_hits
        for p in range(len(h.pairs)):
            key = (int(h.pairs[p, 0]), int(h.pairs[p, 1]))
            if k == 0 and not h.pair_new[p]:
                resting.add(key)
            elif key not in best or h.impact[p] > best[key][0]:
                best[key] = (float(h.impact[p]), offset + int(h.pair_step[p]))
        traces.append(res.cell_trace)
        offset += res.cell_trace.shape[0]
    keys = sorted(k for k in best if k not in resting)
    hits = SimpleNamespace(pairs=np.array(keys, dtype=np.int64).reshape(-1, 2),
                           impact=np.array([best[k][0] for k in keys]),
                           pair_step=np.array([best[k][1] for k in keys], dtype=np.int64),
                           pair_new=np.ones(len(keys), dtype=bool))
    return SimpleNamespace(cell_trace=np.concatenate(traces), agent_hits=hits, calls=len(log))


def spy_plan(env):
    """Record the paths of every ``plan`` call."""
    ex = env._executor
    log = []
    orig = ex.plan

    def plan(*args, **kwargs):
        paths = orig(*args, **kwargs)
        log.append(paths)
        return paths

    ex.plan = plan
    return log


def instrument(env):
    """Count the calls the executor makes into each layer."""
    ex = env._executor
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


def check_state(env, obs, rewards, info, unique):
    """Invariants of every state of a kinematic env."""
    n = env.num_agents
    assert obs.shape == env.observation_space.shape and obs.dtype == np.float32
    assert np.isfinite(obs).all() and obs.min() >= 0.0 and obs.max() <= 1.0
    assert rewards.shape == (n,) and rewards.dtype == np.float32 and np.isfinite(rewards).all()
    mask = info["action_mask"]
    assert mask.shape == (n, env.action_width * env.action_height) and mask.any(axis=1).all()
    pos = env.agent_positions
    assert pos.shape == (n, 2) and pos.dtype == np.int32
    assert (pos[:, 0] >= 0).all() and (pos[:, 0] < env.map_width).all()
    assert (pos[:, 1] >= 0).all() and (pos[:, 1] < env.map_height).all()
    assert (env.gt_map[pos[:, 1], pos[:, 0]] != OCC).all()               # nobody inside a wall
    ex = env._executor
    assert np.isfinite(ex.positions).all() and np.isfinite(ex.twists).all()
    assert np.array_equal(ex.cell_positions, pos)                        # env and executor agree
    assert (np.abs(ex.positions - pos) <= 0.5 + 1e-9).all()              # a cell is the rounded continuous position
    stats = info["execution"]
    assert set(stats) == EXEC_KEYS and stats["backend"] == "kinematic"
    assert stats["wall_hits"] >= 0 and stats["agent_hits"] >= 0
    assert 0.0 <= stats["safety_feasible_fraction"] <= 1.0 and 0.0 <= stats["safety_modified_fraction"] <= 1.0
    assert 0.0 <= stats["mean_speed"] <= V_MAX + 1e-6
    assert stats["shared_cells"] == n - len({tuple(p) for p in pos})
    if unique:
        assert stats["shared_cells"] == 0
    assert info["collisions"] == stats["wall_hits"] + stats["agent_hits"]
    assert info["collision_counts"]["wall"] == stats["wall_hits"]
    assert info["collision_counts"]["agent"] == stats["agent_hits"]
    assert env.global_map.min() >= -1 and env.global_map.max() <= 1
    assert 0.0 <= info["coverage"] <= 1.0


def run_episode(env, decisions, seed=0, unique=False, all_valid=True):
    """Random valid goals for ``decisions`` decisions; checks every state, returns the list of infos."""
    obs, info = env.reset(seed=seed)
    check_state(env, obs, np.zeros(env.num_agents, dtype=np.float32), info, unique)
    rng = np.random.default_rng(seed)
    infos, cov = [info], [info["coverage"]]
    for _ in range(decisions):
        obs, rewards, terminated, truncated, info = env.step(valid_actions(info["action_mask"], rng))
        check_state(env, obs, rewards, info, unique)
        if all_valid:
            assert info["invalid_goals"] == 0
        assert not terminated
        cov.append(info["coverage"])
        infos.append(info)
    assert all(b >= a for a, b in zip(cov, cov[1:])), "coverage must not decrease"
    assert cov[-1] > cov[0]
    return infos


# ---------------------------------------------------------------------------------------------------------- the stack
def stack_cases():
    """Every global planner, local planner and controller and the filter off, at least once each, the rest at default."""
    base = dict(global_planner="astar", local_planner="orca", safety_filter="cbf", controller="pid")
    cases = [dict(base, global_planner=g) for g in GLOBALS]
    cases += [dict(base, local_planner=l) for l in LOCALS if l != "orca"]
    cases += [dict(base, safety_filter=None)]
    cases += [dict(base, controller=c) for c in CONTROLLERS if c != "pid"]
    cases += [dict(base, global_planner="cbs", local_planner="apf", safety_filter=None, controller="lqr"),
              dict(base, global_planner="rrt_star", local_planner="dwa", controller="mpc"),
              dict(base, global_planner="flow_field", local_planner="teb", safety_filter=None, controller="smc")]
    return cases


def _case_id(c):
    return "-".join(str(c[k]) for k in ("global_planner", "local_planner", "safety_filter", "controller"))


@pytest.mark.parametrize("cfg", stack_cases(), ids=_case_id)
def test_every_component_drives_the_env(cfg):
    env = make_env(5, execution_config=cfg)
    ex = env._executor
    assert ex.global_planner.name == cfg["global_planner"] and ex.local_planner.name == cfg["local_planner"]
    assert ex.controller.name == cfg["controller"]
    assert (ex.safety is None) == (cfg["safety_filter"] is None)
    calls = instrument(env)
    infos = run_episode(env, decisions=8, seed=2, unique=cfg["safety_filter"] is not None)
    assert calls["global"] >= 1 and calls["local"] >= 1 and calls["controller"] >= 1     # every layer was used
    assert (calls["safety"] >= 1) == (cfg["safety_filter"] is not None)
    # the agents really travelled: the executor reports speed and cells changed
    assert max(i["execution"]["mean_speed"] for i in infos[1:]) > 0.5
    if cfg["safety_filter"] is None:
        assert all(i["execution"]["safety_modified_fraction"] == 0.0 for i in infos[1:])


def test_the_stack_matrix_covers_every_registered_component():
    cases = stack_cases()
    assert {c["global_planner"] for c in cases} == set(available_global_planners())
    assert {c["local_planner"] for c in cases} == set(available_local_planners())
    assert {c["controller"] for c in cases} == set(available_controllers())
    assert {c["safety_filter"] for c in cases} == {"cbf", None}


def test_default_stack_is_orca_cbf_pid_on_astar():
    env = make_env(3)
    assert env.execution_mode == "kinematic" and isinstance(env.execution_config, ExecutionConfig)
    ex = env._executor
    assert (ex.global_planner.name, ex.local_planner.name, ex.safety.name, ex.controller.name) == (
        "astar", "orca", "cbf", "pid")


@pytest.mark.parametrize("n, mode, decisions", [(32, "local", 5), (128, "local", 3)])
def test_default_stack_on_the_large_map(n, mode, decisions):
    env = make_env(n, mode, tiles=(5, 5), max_travel_per_decision=5)
    infos = run_episode(env, decisions=decisions, seed=1)
    assert env.map_width == 246 and env.map_height == 146
    assert all(i["execution"]["safety_feasible_fraction"] > 0.9 for i in infos[1:])
    # a few decisions of exploration: the team moved and revealed ground
    assert max(i["execution"]["mean_speed"] for i in infos[1:]) > 1.0


def test_default_stack_in_map_mode_with_v2_rewards_and_all_options():
    env = make_env(8, reward_config=RewardConfig.v2(), neighbor_obs="knn", aux_obs=True,
                   fault_config=FaultConfig(enabled=True, shutdown_rate=0.01, actuator_rate=0.01, collision_breakdown=True))
    obs, info = env.reset(seed=4)
    rng = np.random.default_rng(4)
    for _ in range(8):
        obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
        check_state(env, obs, r, info, unique=False)
        assert info["aux"].shape == (8, env.aux_dim) and info["knn"].shape[0] == 8
        if te or tr:
            break


def test_stateful_controllers_are_reset_with_the_episode():
    """Running the same episode twice on one env instance gives the same result, also for a controller that learns online."""
    env = make_env(4, execution_config={"controller": "gp"})

    def episode():
        obs, info = env.reset(seed=6)
        rng = np.random.default_rng(6)
        pos = []
        for _ in range(5):
            obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
            pos.append(env.agent_positions.copy())
        return np.array(pos), r

    (p1, r1), (p2, r2) = episode(), episode()
    assert np.array_equal(p1, p2) and np.array_equal(r1, r2)


# ---------------------------------------------------------------------------------------------------- execution_config
def test_execution_config_accepts_a_dataclass_a_dict_or_none():
    cfg = ExecutionConfig(local_planner="apf", safety_filter=None, controller="lqr")
    assert make_env(2, execution_config=cfg).execution_config is cfg
    env = make_env(2, execution_config={"global_planner": "dijkstra", "controller": "smc", "safety_filter": None})
    assert isinstance(env.execution_config, ExecutionConfig)
    assert (env._executor.global_planner.name, env._executor.controller.name) == ("dijkstra", "smc")
    assert env._executor.safety is None
    assert make_env(2, execution_config=None).execution_config == ExecutionConfig()


def test_execution_config_rejects_unknown_keys_types_and_names():
    with pytest.raises(ValueError, match="unknown execution_config keys"):
        make_env(2, execution_config={"global_plannr": "astar"})
    with pytest.raises(TypeError, match="execution_config must be"):
        make_env(2, execution_config="astar")
    with pytest.raises(KeyError, match="unknown planner"):
        make_env(2, execution_config={"local_planner": "nope"})


def test_execution_config_dict_takes_the_nested_limits_and_plant_as_dicts():
    """A JSON-style override needs no dataclass: ``limits`` and ``plant`` are given as dicts and reach the executor."""
    env = make_env(3, execution_config={"limits": {"v_max": 3.0, "radius": 0.3}, "plant": {"gain": [0.9, 0.9, 1.0]}})
    ex = env._executor
    assert ex.limits.v_max == 3.0 and ex.limits.radius == 0.3 and ex.limits.a_max == RobotLimits().a_max
    assert tuple(ex.config.plant.gain) == (0.9, 0.9, 1.0) and ex.config.plant.damping == PlantParams().damping
    obs, info = env.reset(seed=0)
    for _ in range(2):
        obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], np.random.default_rng(0)))
    assert info["execution"]["mean_speed"] <= 3.0 + 1e-6                          # the tighter limit is the one in force
    ready = ExecutionConfig(limits=RobotLimits(v_max=2.5))                        # instances are still passed through
    assert make_env(2, execution_config={"limits": ready.limits})._executor.limits.v_max == 2.5


@pytest.mark.parametrize("key, cls_name", [("limits", "RobotLimits"), ("plant", "PlantParams")])
def test_a_nested_dict_with_an_unknown_field_is_named(key, cls_name):
    with pytest.raises(ValueError, match=rf"unknown execution_config\['{key}'\] keys \['bogus'\]"):
        make_env(2, execution_config={key: {"bogus": 1.0}})


def test_the_grid_backend_leaves_the_execution_config_alone():
    env = MultiAgentExplorationEnv(num_agents=2, execution_mode="grid", execution_config={"x": 1})
    assert env.execution_mode == "grid" and env.execution_config == {"x": 1} and env._executor is None
    assert "execution" not in env.reset(seed=0)[1]


# --------------------------------------------------------------------------------------- shared step bookkeeping
def test_reset_is_the_same_in_both_backends_and_stay_rewards_agree():
    """Spawn, masks and the first observation do not depend on the backend (the RNG stream is untouched), and when nobody
    moves the reward is the grid backend's to the last digit: every term after the motion is shared code."""
    envs = {m: make_env(5, execution_mode=m) for m in ("grid", "kinematic")}
    first = {m: e.reset(seed=11) for m, e in envs.items()}
    assert np.array_equal(first["grid"][0], first["kinematic"][0])
    assert np.array_equal(envs["grid"].agent_positions, envs["kinematic"].agent_positions)
    assert np.array_equal(first["grid"][1]["action_mask"], first["kinematic"][1]["action_mask"])
    for _ in range(3):
        out = {m: e.step(stay(e)) for m, e in envs.items()}
        (og, rg, tg, ug, ig), (ok, rk, tk, uk, ik) = out["grid"], out["kinematic"]
        assert np.array_equal(envs["grid"].agent_positions, envs["kinematic"].agent_positions)
        assert np.array_equal(og, ok)
        assert np.allclose(rg, rk, atol=1e-6) and rg.dtype == rk.dtype == np.float32
        assert (tg, ug) == (tk, uk) and ig["coverage"] == ik["coverage"]
        assert ig["collision_counts"] == ik["collision_counts"] and ig["collisions"] == ik["collisions"] == 0
        assert ik["execution"]["mean_speed"] == 0.0 and ik["execution"]["safety_modified_fraction"] == 0.0


def test_info_keys_and_reward_shapes_agree_between_the_backends():
    out = {}
    for m in ("grid", "kinematic"):
        env = make_env(6, execution_mode=m, reward_config=RewardConfig.v2())
        obs, info0 = env.reset(seed=3)
        rng = np.random.default_rng(3)
        obs, r, te, tr, info = env.step(valid_actions(info0["action_mask"], rng))
        out[m] = (info0, r, te, tr, info, obs)
    (g0, rg, tg, ug, gi, og), (k0, rk, tk, uk, ki, ok) = out["grid"], out["kinematic"]
    assert set(ki) == set(gi) | {"execution"} and set(k0) == set(g0) | {"execution"}
    assert set(gi) == set(g0)
    assert rg.shape == rk.shape == (6,) and rg.dtype == rk.dtype == np.float32
    assert og.shape == ok.shape and og.dtype == ok.dtype
    assert set(ki["collision_counts"]) == set(gi["collision_counts"]) == {"wall", "agent", "dynamic"}
    for key, value in gi.items():
        assert type(ki[key]) is type(value), key
        if isinstance(value, np.ndarray):
            assert ki[key].shape == value.shape and ki[key].dtype == value.dtype, key
    assert type(tg) is type(tk) and type(ug) is type(uk)
    assert k0["execution"]["backend"] == "kinematic" and set(k0["execution"]) == EXEC_KEYS


def test_travel_cost_and_progress_follow_the_cells_and_the_path():
    """One robot along an open corridor: ``travel_cost`` is paid once per micro-step that changes the cell and
    ``progress_coef`` once per cell advanced along the path."""
    def decision(**reward):
        env = scene([(12, 10)], reward_config=RewardConfig(**reward))
        r = env.step([flat(22, 10)])[1]
        return float(r[0]), int(env.agent_positions[0, 0]) - 12

    base, dx = decision()
    assert 3 <= dx <= 5                                     # 5 micro-steps from rest cover 4.5 cells at most
    costly, dx2 = decision(travel_cost=-0.05)
    assert dx2 == dx
    assert (costly - base) / -0.04 == pytest.approx(dx, abs=1e-3)   # one payment per cell change, one cell per micro-step
    progressive, _ = decision(progress_coef=0.02)
    progress = (progressive - base) / 0.02
    assert progress == pytest.approx(round(progress), abs=1e-3) and abs(round(progress) - dx) <= 1


LIDAR_ONLY = RewardConfig(step_penalty=0.0, invalid_goal_penalty=0.0, no_progress_penalty=0.0, collision_penalty=0.0,
                          proximity_penalty_near=0.0, proximity_penalty_close=0.0, revisit_penalty=0.0, travel_cost=0.0,
                          frontier_utility_coef=0.0, path_length_coef=0.0, team_delta_free_coef=0.0, success_bonus=0.0)


def replay_lidar(env, before, start, status0, res, info, cfg=LIDAR_ONLY, cutoff=True):
    """Independent replay of the sweeps of one decision from the recorded micro-step cells -> ``(map, rewards, sweeps)``.

    Agents that changed cell sweep (an ACTUATOR_FAILED agent once, from its cell, at the first micro-step; a robot that was
    SHUTDOWN at the start never), all reading the same map within a micro-step, and each new cell pays
    ``weight / (number of sweeps that reveal it)`` to each of them. A robot shut down by a contact senses only before the
    micro-step of that contact (``cutoff``)."""
    n = env.num_agents
    stop = np.full(n, res.cell_trace.shape[0])
    hits = res.agent_hits
    strong = hits.pair_new & (hits.impact >= env.fault_config.impact_threshold)
    for i in np.flatnonzero((env.agent_status == SHUT) & (status0 != SHUT)):
        stop[i] = min(int(t) for p, t in zip(hits.pairs[strong], hits.pair_step[strong]) if i in p)
    expect_map, expect_r = before.copy(), np.zeros(n)
    prev, sweeps = start, 0
    for t in range(res.cell_trace.shape[0]):
        cells = res.cell_trace[t]
        sweep = ((cells != prev).any(axis=1) & (status0 != SHUT)) | ((status0 == ACT_FAIL) & (t == 0))
        if cutoff:
            sweep &= t < stop
        prev = cells
        seen = {}
        for i in np.flatnonzero(sweep):
            _, found = kernels.batch_lidar_new_cells(cells[i:i + 1], expect_map, env.gt_map, env.lidar_radius,
                                                     env.lidar_rays)
            for x, y in found:
                seen.setdefault((int(x), int(y)), []).append(i)
        for (x, y), who in seen.items():
            weight = cfg.obstacle_cell_reward if env.gt_map[y, x] == OCC else cfg.free_cell_reward
            for i in who:
                expect_r[i] += weight / len(who)
            expect_map[y, x] = OCC if env.gt_map[y, x] == OCC else FREE
        sweeps += len(seen)
    expect_r[status0 != ACT] = 0.0                          # an agent that was down for the whole decision earns nothing
    return expect_map, expect_r, sweeps


def test_lidar_of_every_micro_step_cell_is_credited_like_the_grid_backend():
    """Map and rewards after a decision equal the replay of the sweeps of every recorded micro-step cell."""
    env = make_env(7, reward_config=LIDAR_ONLY, fault_config=FaultConfig(enabled=True))
    obs, info = env.reset(seed=8)
    env.inject_fault(5, "actuator")
    env.inject_fault(6, "shutdown")
    log = spy_run(env)
    rng = np.random.default_rng(8)
    swept_cells = 0
    for _ in range(4):
        before, start, status0 = env.global_map.copy(), env.agent_positions.copy(), env.agent_status
        obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
        expect_map, expect_r, swept = replay_lidar(env, before, start, status0, log[-1], info)
        swept_cells += swept
        assert np.array_equal(env.global_map, expect_map)
        assert np.allclose(r, expect_r, atol=1e-5), (r, expect_r)
    assert swept_cells > 50                                 # the test looked at real discoveries


def test_a_robot_shut_down_by_a_contact_stops_there_and_senses_only_until_the_contact():
    """Robot 1 drives into the resting robot 0 on a corridor with unknown rooms around it and is shut down in its third
    micro-step. It stays where the contact left it, short of the resting robot and frozen for the rest of the decision, and
    what it would have seen after the contact is not revealed by it. The lower index rests: the victim is the faster robot,
    which the tie rule (both members) plus the failure cap (lowest index first) would not give."""
    env = scene([(19, 10), (16, 10)], reward_config=LIDAR_ONLY,
                execution_config=dict(safety_filter=None, local_planner_kwargs=BLIND),
                fault_config=FaultConfig(enabled=True, collision_breakdown=True, impact_threshold=0.5))
    env.global_map[:, 12:40] = UNKNOWN                                    # the rooms the robot drives through ...
    env.global_map[10, 12:40] = FREE                                      # ... except the row it drives along
    env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
    log = spy_run(env)
    before, start, status0 = env.global_map.copy(), env.agent_positions.copy(), env.agent_status
    obs, r, te, tr, info = env.step([flat(19, 10), flat(23, 10)])
    assert info["invalid_goals"] == 0 and info["execution"]["agent_hits"] == 1
    res = merge_runs(log)
    contact = 2
    assert res.agent_hits.pairs.tolist() == [[0, 1]] and res.agent_hits.pair_step.tolist() == [contact]
    assert res.calls == 5                                                 # one call per micro-step: the robots are in reach
    assert info["agent_status"].tolist() == [ACT, SHUT]                   # the faster one breaks down
    wreck = env.agent_positions[1]
    assert (res.cell_trace[contact:, 1] == wreck).all()                   # frozen from the contact on ...
    assert env._executor.positions[1, 0] < 19.0 and np.allclose(env._executor.twists[1], 0.0)   # ... short of robot 0
    assert np.array_equal(env.agent_positions[0], [19, 10])
    expect_map, expect_r, _ = replay_lidar(env, before, start, status0, res, info)
    assert np.array_equal(env.global_map, expect_map) and np.allclose(r, expect_r, atol=1e-5)
    no_cutoff, _, _ = replay_lidar(env, before, start, status0, res, info, cutoff=False)
    assert not np.array_equal(no_cutoff, expect_map)                      # the cutoff changed what was revealed


def wreck_scene(backend, **kw):
    """Robots 0, 1, 2 on the corridor row 10 at x = 13, 16, 19 (three cells apart); every contact is a breakdown."""
    return scene([(13, 10), (16, 10), (19, 10)], execution_mode=backend, max_travel_per_decision=8,
                 execution_config=dict(safety_filter=None, local_planner_kwargs=BLIND) if backend == "kinematic" else None,
                 reward_config=RewardConfig(collision_agent_penalty=-1.0, proximity_penalty_near=0.0,
                                            proximity_penalty_close=0.0),
                 fault_config=FaultConfig(enabled=True, collision_breakdown=True, impact_threshold=0.5,
                                          max_failed_fraction=0.67), **kw)


def test_a_wreck_does_not_drive_on_and_nobody_pays_for_touching_it_afterwards():
    """Robot 0 is sent to (24, 10) through the resting robots 1 and 2 and is shut down by the first contact. A wreck cannot
    move: it does not go on to hit robot 2, that pair is never charged, and status, contact count and the rewards of the
    two resting robots are the grid backend's."""
    out = {}
    for backend in ("kinematic", "grid"):
        base = wreck_scene(backend)
        r_stay = base.step(stay(base))[1]
        env = wreck_scene(backend)
        log = spy_run(env) if backend == "kinematic" else None
        goals = stay(env)
        goals[0] = flat(24, 10)
        obs, r, te, tr, info = env.step(goals)
        assert info["agent_status"].tolist() == [SHUT, ACT, ACT] and info["collision_counts"]["agent"] == 1
        assert info["collisions"] == 1 and len(info["fault_events"]) == 1
        assert r[2] == r_stay[2]                                          # robot 2 pays nothing ...
        assert r[1] - r_stay[1] == pytest.approx(-1.0, abs=1e-6)          # ... robot 1 pays for the one contact it had
        assert np.array_equal(env.agent_positions[1:], [[16, 10], [19, 10]])
        assert env.agent_positions[0, 0] < 16                             # the wreck stands in front of robot 1
        out[backend] = (info["agent_status"].tolist(), info["collision_counts"], r[1:])
        if log is not None:
            res = merge_runs(log)
            assert res.agent_hits.pairs.tolist() == [[0, 1]]              # robot 2 was never touched
            assert (res.cell_trace[int(res.agent_hits.pair_step[0]):, 0] == env.agent_positions[0]).all()
            assert env._executor.positions[0, 0] < 16.0 and np.allclose(env._executor.twists[0], 0.0)
    assert out["kinematic"][:2] == out["grid"][:2] and np.allclose(out["kinematic"][2], out["grid"][2], atol=1e-6)


def rest_and_mover(mode, seed=0):
    """Robot 0 rests at (19, 10), robot 1 drives at it from (16, 10), robot 2 is far away; two of the three may fail."""
    env = scene([(19, 10), (16, 10), (40, 20)], seed=seed, execution_config=UNGUARDED,
                fault_config=FaultConfig(enabled=True, collision_breakdown=True, impact_threshold=0.5, breakdown_mode=mode,
                                         max_failed_fraction=0.67))
    obs, r, te, tr, info = env.step([flat(19, 10), flat(23, 10), flat(40, 20)])
    assert info["execution"]["agent_hits"] == 1
    return info["agent_status"].tolist()


def test_the_speeds_of_the_contact_reach_the_breakdown_of_the_faster_robot():
    """With both robots breaking down under a tie (equal speeds), the cap of two failures would take both of them; only the
    speeds of the contact single the moving robot out."""
    assert rest_and_mover("faster") == [ACT, SHUT, ACT]


def test_the_other_breakdown_modes_work_through_the_env():
    assert rest_and_mover("both") == [SHUT, SHUT, ACT]
    outcomes = [rest_and_mover("random_one", seed=s) for s in range(6)]
    assert all(o[2] == ACT and sorted(o[:2]) == [ACT, SHUT] for o in outcomes)     # exactly one member of the pair
    assert {o.index(SHUT) for o in outcomes} == {0, 1}                            # ... and the draw is not a constant
    assert outcomes == [rest_and_mover("random_one", seed=s) for s in range(6)]   # ... but a function of the seed


def test_individual_discovery_shares_add_up_to_the_cells_found():
    def run(coef):
        env = make_env(6, reward_config=RewardConfig(individual_discovery_coef=coef))
        obs, info = env.reset(seed=9)
        rng = np.random.default_rng(9)
        out = []
        for _ in range(3):
            obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
            out.append((r, info["new_free"] + info["new_obstacles"]))
        return out

    plain, credited = run(0.0), run(0.01)
    for (r0, cells0), (r1, cells1) in zip(plain, credited):
        assert cells0 == cells1 > 0
        assert float((r1 - r0).sum()) == pytest.approx(0.01 * cells1, abs=1e-4)      # each cell's shares sum to one


# --------------------------------------------------------------------------------------------------- wall events
UNGUARDED = dict(safety_filter=None, local_planner_kwargs=BLIND)   # neither ORCA nor a filter knows about the walls


def stale_wall_scene(other=(40, 20), **kw):
    """The thin wall x = 10 (rows 7..9) is remembered as free, so A* leads straight through it: agent 0 stands at (7, 8) with
    the goal (13, 8) on the other side, agent 1 stands at ``other`` (far away by default)."""
    env = scene([(7, 8), other], **kw)
    assert env.gt_map[8, 10] == OCC and env.gt_map[8, 9] == 0 and env.gt_map[8, 11] == 0
    env.global_map[8, 10] = FREE                                          # the stale cell
    env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
    return env


def test_a_robot_commanded_into_a_wall_is_penalised_and_stops_in_front_of_it():
    """Built with a stale known map: the wall cell (10, 8) is FREE for the planner but occupied in the ground truth. The
    robot is commanded through it by a stack that does not look at walls (blind ORCA, no filter)."""
    def decision(**reward):
        env = stale_wall_scene(reward_config=RewardConfig(**reward), execution_config=UNGUARDED)
        goals = stay(env)
        goals[0] = flat(13, 8)
        path_log = spy_plan(env)
        obs, r, te, tr, info = env.step(goals)
        assert [tuple(p) for p in path_log[0][0].points[:5].astype(int)] == [(7, 8), (8, 8), (9, 8), (10, 8), (11, 8)]
        return env, r, info

    env, r_legacy, info = decision()                                      # collision_wall_penalty 0 -> collision_penalty
    assert info["execution"]["wall_hits"] == 1 and info["execution"]["agent_hits"] == 0
    assert info["collision_counts"] == {"wall": 1, "agent": 0, "dynamic": 0} and info["collisions"] == 1
    x, y = env.agent_positions[0]
    assert (x, y) == (9, 8) and env.gt_map[y, x] != OCC                   # stopped one cell before the wall
    assert env._executor.positions[0, 0] < 9.5                            # ... and never entered its cell
    assert np.array_equal(env.agent_positions[1], [40, 20])
    _, r_wall, _ = decision(collision_wall_penalty=-1.0)
    assert r_wall[0] - r_legacy[0] == pytest.approx(-1.0 - -0.35, abs=1e-6)   # the wall term replaces the legacy penalty
    assert r_wall[1] == r_legacy[1]                                       # nobody else pays
    _, r_free, _ = decision(collision_penalty=0.0)
    assert r_legacy[0] - r_free[0] == pytest.approx(-0.35, abs=1e-6)      # ... and the legacy penalty is what was charged


def test_the_default_stack_stops_in_front_of_the_stale_wall_without_a_wall_hit():
    """The same commanded path with ORCA and the CBF: both see the wall points, the robot brakes and no event is raised."""
    env = stale_wall_scene()
    goals = stay(env)
    goals[0] = flat(13, 8)
    for _ in range(3):
        obs, r, te, tr, info = env.step(goals)
        assert info["execution"]["wall_hits"] == 0 and info["collisions"] == 0
        assert env._executor.positions[0, 0] <= 9.5 and env.agent_positions[0, 0] <= 9


def test_a_stopped_robot_with_wall_hit_abort_does_not_advance_again_in_the_decision():
    """The executor keeps a robot that hit a wall stopped for the rest of the decision, whatever ``wall_hit_abort`` is."""
    cells = {}
    for abort in (False, True):
        env = stale_wall_scene(reward_config=RewardConfig(wall_hit_abort=abort), execution_config=UNGUARDED)
        log = spy_run(env)
        goals = stay(env)
        goals[0] = flat(13, 8)
        env.step(goals)
        res = log[0]
        assert res.wall_hit[0] and res.aborted[0] and not res.wall_hit[1]
        hit = int(res.wall_hit_step[0])
        assert (res.cell_trace[hit:, 0] == res.cell_trace[hit, 0]).all()   # frozen from the hit on
        cells[abort] = env.agent_positions.copy()
    assert np.array_equal(cells[False], cells[True])


# ------------------------------------------------------------------------------------------------- fault interplay
def test_a_shutdown_agent_is_static_for_the_executor_and_an_obstacle_of_the_planning_map():
    """Wreck at (18, 10) in the middle of the room; agent 1 has to go from (12, 10) to (25, 10) around it."""
    env = scene([(18, 10), (12, 10)], fault_config=FaultConfig(enabled=True), execution_config=dict(sensing_radius=8.0))
    env.inject_fault(0, "shutdown")
    env.step(stay(env))
    ex = env._executor
    wreck_xy = ex.positions[0].copy()
    d = env._ensure_derived()
    assert env.dyn_occupied[10, 18] and d.planning[10, 18] == OCC        # obstacle of the planning map ...
    assert env.global_map[10, 18] == FREE                                # ... but the shared known map is untouched
    neigh, pts = ex.sense(status=env.agent_status)                       # ... and a static neighbour for the executor
    row = neigh[1][np.isfinite(neigh[1][:, 0])]
    assert len(row) == 1 and row[0, 5] == 1.0 and np.allclose(row[0, :2], [18, 10]) and np.allclose(row[0, 2:4], 0.0)

    plans = spy_plan(env)
    runs = spy_run(env)
    goals = stay(env)
    for _ in range(4):
        goals[1] = flat(25, 10)
        obs, r, te, tr, info = env.step(goals)
        assert info["agent_status"].tolist() == [SHUT, ACT] and r[0] == 0.0
        assert np.array_equal(env.agent_positions[0], [18, 10])           # the wreck stays where it is
        assert np.allclose(ex.positions[0], wreck_xy) and np.allclose(ex.twists[0], 0.0)
        assert info["execution"]["agent_hits"] == 0 and info["execution"]["wall_hits"] == 0
    for paths in plans:
        points = paths[1].points
        assert not (points == [18.0, 10.0]).all(axis=1).any()            # no planned path crosses the wreck
    assert len(plans[0][1].points) > 14                                  # the first one is a detour around the direct 13 cells
    assert env.agent_positions[1, 0] > 18                                # agent 1 got past
    assert min(np.hypot(*(res.positions[1] - wreck_xy)) for res in runs) > 0.85 - 1e-6   # never closer than the barrier


def test_an_actuator_failed_agent_keeps_sensing_a_shutdown_agent_does_not():
    def known_after(kind):
        env = scene([(6, 4), (44, 26)], known=False, fault_config=FaultConfig(enabled=True))
        env.inject_fault(0, kind)
        env.global_map[:] = UNKNOWN                                       # nothing known anywhere
        env._prev_explored_free = 0
        before = env.agent_positions.copy()
        goals = stay(env)
        obs, r, te, tr, info = env.step(goals)                            # agent 1 stays too: only agent 0 can reveal something
        assert np.array_equal(env.agent_positions, before)               # a failed agent never moves
        assert np.array_equal(env._executor.positions[0], before[0].astype(float))
        assert r[0] == 0.0
        return env, info

    env, info = known_after("actuator")
    known = np.argwhere(env.global_map != UNKNOWN)[:, ::-1]               # (x, y)
    assert len(known) > 20 and info["new_free"] + info["new_obstacles"] == len(known)
    assert (np.abs(known - [6, 4]).max(axis=1) <= env.lidar_radius).all()  # everything came from the lidar at (6, 4)
    assert info["agent_status"].tolist() == [ACT_FAIL, ACT]
    env, info = known_after("shutdown")
    assert not (env.global_map != UNKNOWN).any() and info["new_free"] == info["new_obstacles"] == 0


def head_on(safety, decisions=5, known=True, reward=None, **reward_kw):
    """Two robots on the open corridor row 10 that drive at each other; ORCA is blind, so only the filter can help."""
    env = scene([(12, 10), (24, 10)], known=known, reward_config=reward or RewardConfig(**reward_kw),
                execution_config=dict(safety_filter=safety, local_planner_kwargs=BLIND),
                fault_config=FaultConfig(enabled=True, collision_breakdown=True))
    hist = []
    for _ in range(decisions):
        obs, r, te, tr, info = env.step([flat(26, 10), flat(10, 10)])
        hist.append((r, info))
        if info["fault_counts"]["SHUTDOWN"]:
            break
    return env, hist


def test_collision_breakdown_shuts_a_robot_down_after_a_head_on_contact_without_the_filter():
    env, hist = head_on(None, collision_agent_penalty=-0.35)
    r, info = hist[-1]
    hits = sum(i["execution"]["agent_hits"] for _, i in hist)
    assert hits >= 1 and sum(i["collision_counts"]["agent"] for _, i in hist) == hits
    down = np.flatnonzero(info["agent_status"] == SHUT)
    assert len(down) == 1 and info["fault_counts"]["SHUTDOWN"] == 1        # max_failed_fraction 0.5 of two robots
    events = [e for _, i in hist for e in i["fault_events"]]
    assert len(events) == 1 and events[0]["cause"] == "collision" and events[0]["kind"] == "SHUTDOWN"
    x, y = env.agent_positions[down[0]]
    assert env.dyn_occupied[y, x] and info["fleet_lost"] is False           # the wreck is an obstacle now


def test_both_parties_pay_the_agent_collision_penalty():
    """Same scene, penalty -0.35 against -2.35: exactly the difference lands on both robots, once."""
    _, low = head_on(None, collision_agent_penalty=-0.35)
    _, high = head_on(None, collision_agent_penalty=-2.35)
    assert len(low) == len(high)
    r0, r1 = low[-1][0], high[-1][0]
    assert low[-1][1]["execution"]["agent_hits"] == 1
    assert np.allclose(r1 - r0, -2.0, atol=1e-5)
    # with the term at zero the legacy collision penalty is charged to both, the same way
    _, legacy = head_on(None)
    _, none = head_on(None, collision_penalty=0.0)
    assert np.allclose(legacy[-1][0] - none[-1][0], -0.35, atol=1e-5)


def test_the_same_head_on_contact_is_prevented_by_the_filter():
    env, hist = head_on(safety="cbf", decisions=8)
    for r, info in hist:
        assert info["execution"]["agent_hits"] == 0 and info["execution"]["wall_hits"] == 0
        assert info["fault_counts"]["SHUTDOWN"] == 0 and info["agent_active"].all()
        assert info["execution"]["shared_cells"] == 0
    assert sum(i["execution"]["safety_modified_fraction"] for _, i in hist) > 0.0          # the filter really acted


def test_a_resting_contact_is_not_a_new_collision():
    """Two robots that already overlap at the start of the decision (0.2 cells apart, in neighbouring cells) and stay put: the
    executor lists the pair, the env neither charges it nor lets the breakdown shut anybody down (threshold 0: even a
    resting contact would be over it)."""
    def decision(penalty):
        env = scene([(10, 10), (11, 10)], reward_config=RewardConfig(collision_penalty=penalty, proximity_penalty_near=0.0,
                                                                   proximity_penalty_close=0.0),
                    fault_config=FaultConfig(enabled=True, collision_breakdown=True, impact_threshold=0.0))
        ex = env._executor
        ex.pos = np.array([[10.4, 10.0], [10.6, 10.0]])
        ex.cell_positions = np.array([[10, 10], [11, 10]], dtype=np.int32)
        log = spy_run(env)
        obs, r, te, tr, info = env.step(stay(env))
        hits = log[0].agent_hits
        assert hits.pairs.tolist() == [[0, 1]] and not hits.pair_new[0]
        return r, info

    (r_charged, info), (r_free, _) = decision(-0.35), decision(0.0)
    assert info["execution"]["agent_hits"] == 0 and info["collisions"] == 0
    assert info["fault_counts"]["SHUTDOWN"] == 0 and info["fault_events"] == []
    assert np.array_equal(r_charged, r_free)


def crowd_episode(breakdown, reward, seed=3, n=10, decisions=8):
    """A clustered fleet of robots that see nothing (blind ORCA, no filter) and touch a lot. The breakdown threshold is out
    of reach: with ``breakdown`` on the decisions are split into several executor calls, nobody is shut down."""
    env = make_env(n, spawn_mode="clustered", reward_config=reward, execution_config=UNGUARDED,
                   fault_config=FaultConfig(enabled=True, collision_breakdown=breakdown, impact_threshold=1e9))
    log = spy_run(env)
    obs, info = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(decisions):
        obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
        out.append((env.agent_positions.copy(), env._executor.positions.copy(), r.copy(), dict(info["execution"])))
    return out, len(log)


@pytest.mark.parametrize("progress_coef", [0.0, 0.02])
def test_splitting_a_decision_for_the_breakdown_leaves_the_motion_alone(progress_coef):
    """The cells, the continuous positions, the contacts, the wall hits, the safety statistics and the rewards (the progress
    reward included: it is computed from the arc length of the whole decision, not summed over rounded per-call values)
    of a decision are the same whether it runs as one executor call or as several."""
    reward = RewardConfig.v2(progress_coef=progress_coef)
    (one, calls_one), (split, calls_split) = crowd_episode(False, reward), crowd_episode(True, reward)
    assert calls_one == 8 and calls_split > 3 * calls_one                         # the decisions really were split
    assert sum(x[3]["agent_hits"] for x in one) > 30 and sum(x[3]["wall_hits"] for x in one) > 0   # ... with events in them
    for x, y in zip(one, split):
        assert np.array_equal(x[0], y[0]) and np.allclose(x[1], y[1], atol=1e-9)
        assert x[3] == y[3]                                                       # hits, wall hits, speed, safety shares
        assert np.allclose(x[2], y[2], atol=1e-6)


def test_the_progress_of_a_split_decision_keeps_the_slow_movement_of_a_crowd():
    """Summing the executor's per-call values (whole cells each) would drop most of the progress of a robot that creeps at
    0.4 cells per micro-step: the default stack in a crowd lost a third of it. The split decisions report what the single
    call does."""
    def progress(breakdown):
        env = make_env(10, spawn_mode="clustered", reward_config=RewardConfig.v2(),
                       fault_config=FaultConfig(enabled=True, collision_breakdown=breakdown, impact_threshold=1e9))
        seen = []
        orig = env._execute_kinematic

        def wrapped(paths, path_len, rewards):
            out = orig(paths, path_len, rewards)
            seen.append(out.path_progress.copy())
            return out

        env._execute_kinematic = wrapped
        obs, info = env.reset(seed=4)
        rng = np.random.default_rng(4)
        for _ in range(8):
            obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
        return np.array(seen)

    one, split = progress(False), progress(True)
    assert one.sum() > 100 and np.array_equal(one, split)


def test_the_arc_length_of_a_projection_follows_the_polyline():
    from planners.types import Path

    from env import _path_arc

    lshape = Path(points=[(0, 0), (4, 0), (4, 3)])
    uturn = Path(points=[(0, 0), (4, 0), (4, 1), (0, 1)])                        # comes back 1 cell from its first leg
    paths = [lshape, lshape, lshape, uturn, uturn, Path.failure(start=(0, 0)), Path(points=[(2, 2)]), uturn]
    xy = np.array([[2.0, 0.2], [4.1, 1.5], [9.0, 9.0], [2.0, 0.5], [2.0, 1.0], [1.0, 1.0], [5.0, 5.0], [2.0, 0.6]])
    arc = _path_arc(paths, xy, 0.25)
    assert arc[0] == pytest.approx(2.0)                                           # beside the first leg
    assert arc[1] == pytest.approx(4.0 + 1.5)                                     # along the second one
    assert arc[2] == pytest.approx(4.0 + 3.0)                                     # far beyond: the end point
    assert arc[3] == pytest.approx(2.0)                                           # equally near both legs: the first wins ...
    assert arc[4] == pytest.approx(4.0 + 1.0 + 2.0)                               # ... but on the return leg it is progress
    assert arc[5] == 0.0 and arc[6] == 0.0                                        # failed and one-point paths
    assert arc[7] == pytest.approx(2.0)                                           # 0.2 farther than the return leg: a tie
    assert _path_arc([], np.zeros((0, 2)), 0.25).shape == (0,)


def test_the_arc_length_matches_the_progress_the_executor_reports():
    """``_path_arc`` is the executor's projection rule: for whole decisions the difference of the end and start arcs is
    what ``ExecutionResult.path_progress`` says."""
    from env import _path_arc

    env = make_env(6)
    ex = env._executor
    plans, runs = spy_plan(env), spy_run(env)
    obs, info = env.reset(seed=1)
    rng = np.random.default_rng(1)
    checked = 0
    for _ in range(8):
        start = ex.positions
        obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
        arc = _path_arc(plans[-1], runs[-1].positions, ex.config.path_tol) - _path_arc(plans[-1], start, ex.config.path_tol)
        assert np.array_equal(np.rint(np.maximum(arc, 0.0)).astype(np.int32), runs[-1].path_progress)
        checked += int(runs[-1].path_progress.sum())
    assert checked > 30                                                           # real progress was compared


def test_a_call_of_several_micro_steps_never_contains_a_new_contact():
    """The reason a decision can be split only at the contacts: a call is made longer than one micro-step only when no two
    robots can touch in it, so every new contact, and with it every breakdown, ends a call of a single micro-step."""
    lengths, contacts, shutdowns = [], 0, 0
    for seed in (0, 2, 4):
        env = make_env(5, execution_config=UNGUARDED,
                       fault_config=FaultConfig(enabled=True, collision_breakdown=True, max_failed_fraction=0.9))
        log = spy_run(env)
        obs, info = env.reset(seed=seed)
        rng = np.random.default_rng(seed)
        for _ in range(25):
            obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
        shutdowns += info["fault_counts"]["SHUTDOWN"]
        for res in log:
            lengths.append(res.cell_trace.shape[0])
            contacts += int(res.agent_hits.pair_new.sum())
            if res.cell_trace.shape[0] > 1:
                assert not res.agent_hits.pair_new.any()
    assert max(lengths) > 1 and min(lengths) == 1                                 # both kinds of calls were made
    assert contacts >= 20 and shutdowns >= 5                                      # ... with contacts and breakdowns


@pytest.mark.parametrize(
    "positions, status, limit, expect",
    [
        ([(10, 10), (16, 10)], [ACT, ACT], 5, 2),        # 6 apart: 5.3 beyond contact, two micro-steps close in 2 + 2 <= 5.3
        ([(10, 10), (18, 10)], [ACT, ACT], 5, 3),
        ([(10, 10), (16, 10)], [ACT, ACT], 1, 1),        # never above the limit
        ([(10, 10), (11, 10)], [ACT, ACT], 5, 1),        # a contact may happen at once: run alone
        ([(10, 10), (16, 10)], [SHUT, ACT], 5, 2),       # one mover is enough to close in
        ([(10, 10), (11, 10)], [SHUT, SHUT], 5, 5),      # nobody can move
        ([(10, 10), (11, 10)], [ACT_FAIL, SHUT], 5, 5),
        ([(10, 10), (40, 20)], [ACT, ACT], 5, 5),        # far apart
    ],
)
def test_contact_free_steps_follow_the_gap_between_the_robots(positions, status, limit, expect):
    env = scene(positions)
    env._sync_executor()
    assert env._contact_free_steps(np.array(status, dtype=np.int8), limit) == expect


def test_a_lone_robot_is_never_split():
    env = scene([(10, 10)], fault_config=FaultConfig(enabled=True, collision_breakdown=True))
    log = spy_run(env)
    env.step([flat(20, 10)])
    assert len(log) == 1 and log[0].cell_trace.shape[0] == env.max_travel_per_decision


def test_a_wall_hit_robot_stays_frozen_across_the_calls_of_a_split_decision():
    """Inside one call the executor keeps a robot that hit a wall stopped for the rest of the decision. When the decision is
    split for the breakdown the robot is passed on as frozen: the hit is reported once, not by every later call, and the
    outcome is the unsplit one."""
    out = {}
    for breakdown in (False, True):
        env = stale_wall_scene(other=(5, 8), execution_config=UNGUARDED,
                               fault_config=FaultConfig(enabled=True, collision_breakdown=breakdown, impact_threshold=1e9))
        log = spy_run(env)
        goals = stay(env)
        goals[0] = flat(13, 8)
        obs, r, te, tr, info = env.step(goals)
        assert info["collision_counts"]["wall"] == 1 and info["execution"]["wall_hits"] == 1
        assert sum(bool(res.wall_hit[0]) for res in log) == 1                     # one call reports it
        assert env.agent_positions[0].tolist() == [9, 8] and env._executor.positions[0, 0] < 9.5
        out[breakdown] = (env.agent_positions.copy(), r, len(log))
    assert out[False][2] == 1 and out[True][2] > 1
    assert np.array_equal(out[False][0], out[True][0]) and np.allclose(out[False][1], out[True][1], atol=1e-6)


def scripted_run(env, script):
    """Replace ``run`` of the executor by ``script(call, length) -> ExecutionResult``; returns the ``(length, status)`` the
    env handed to every call. The robots stay in their cells, so only the contact records and their timing are scripted."""
    log = []

    def run(paths, n_micro_steps, status=None):
        log.append((int(n_micro_steps), np.array(status)))
        return script(len(log) - 1, int(n_micro_steps))

    env._executor.run = run
    return log


def scripted_result(env, length, contacts=(), speeds=None):
    """``ExecutionResult`` of ``length`` micro-steps with no motion and the ``contacts`` ``(i, j, impact, new)`` reported."""
    n = env.num_agents
    cells = env.agent_positions.copy()
    k = len(contacts)
    hits = AgentHits(
        pairs=np.array([[c[0], c[1]] for c in contacts], dtype=np.int32).reshape(-1, 2),
        impact=np.array([c[2] for c in contacts], dtype=np.float32),
        speeds=np.zeros(n, dtype=np.float32) if speeds is None else np.array(speeds, dtype=np.float32),
        pair_speeds=np.zeros((k, 2), dtype=np.float32), pair_step=np.zeros(k, dtype=np.int32),
        pair_new=np.array([c[3] for c in contacts], dtype=bool))
    return ExecutionResult(
        cell_trace=np.tile(cells, (length, 1, 1)), cell_positions=cells, positions=cells.astype(np.float64),
        headings=np.zeros(n), twists=np.zeros((n, 3)), moved_cells=np.zeros(n, dtype=np.int32),
        path_progress=np.zeros(n, dtype=np.int32), wall_hit=np.zeros(n, dtype=bool),
        wall_hit_step=np.full(n, -1, dtype=np.int32), aborted=np.zeros(n, dtype=bool), agent_hits=hits,
        safety_feasible_frac=np.ones(n, dtype=np.float32), safety_modified_frac=np.zeros(n, dtype=np.float32))


def scripted_decision(calls, positions=((10, 10), (11, 10)), threshold=0.5, **fault):
    """Robots one cell apart (a contact is always possible, so every micro-step is its own call); call ``k`` of the executor
    reports ``calls[k]`` = ``(contacts, speeds)``. Returns ``(status handed to every call, info, rewards)``."""
    env = scene(positions, reward_config=RewardConfig(collision_agent_penalty=-1.0, proximity_penalty_near=0.0,
                                                    proximity_penalty_close=0.0),
                fault_config=FaultConfig(enabled=True, collision_breakdown=True, impact_threshold=threshold, **fault))
    log = scripted_run(env, lambda k, length: scripted_result(env, length, *(calls[k] if k < len(calls) else ((), None))))
    obs, r, te, tr, info = env.step(stay(env))
    assert [length for length, _ in log] == [1] * env.max_travel_per_decision
    return [s.tolist() for _, s in log], info, r


def test_a_pair_is_judged_by_its_strongest_impact_of_the_decision():
    """Contact starts weak and gets stronger while the robots stay overlapped (the pair is no longer ``pair_new`` in the
    second call): the breakdown, like the executor's own once-per-decision record, goes by the largest impact, and the
    pair is charged once."""
    status, info, r = scripted_decision([([(0, 1, 0.2, True)], None), ([(0, 1, 0.9, False)], [0.0, 0.9])])
    assert status[:2] == [[ACT, ACT], [ACT, ACT]] and all(s == [ACT, SHUT] for s in status[2:])   # the mover, from call 3
    assert info["collision_counts"]["agent"] == 1 and info["execution"]["agent_hits"] == 1
    assert len(info["fault_events"]) == 1 and info["fault_events"][0]["step"] == 0


def test_an_impact_exactly_at_the_threshold_breaks_a_robot_down():
    status, info, _ = scripted_decision([([(0, 1, 0.5, True)], [0.5, 0.0])], threshold=0.5)
    assert status[0] == [ACT, ACT] and all(s == [SHUT, ACT] for s in status[1:])
    assert info["fault_counts"]["SHUTDOWN"] == 1


def test_a_pair_is_handed_to_the_breakdown_once_and_a_resting_pair_never():
    # the same strong pair is reported again by every later call, now with equal speeds: handed to the breakdown a second
    # time, "faster" would call that a tie and take the other member too (the cap of two of three allows it)
    calls = [([(0, 1, 0.9, True)], [0.9, 0.0, 0.0])] + [([(0, 1, 0.9, True)], [0.0, 0.0, 0.0])] * 4
    positions = ((10, 10), (11, 10), (40, 20))
    status, info, r = scripted_decision(calls, positions, max_failed_fraction=0.67)
    assert status[0] == [ACT] * 3 and all(s == [SHUT, ACT, ACT] for s in status[1:])
    assert info["fault_counts"]["SHUTDOWN"] == 1 and info["collision_counts"]["agent"] == 1
    # a pair that overlapped when the decision began is not new: no charge, no breakdown, however hard it is reported
    resting = [([(0, 1, 5.0, False)], [5.0, 0.0, 0.0])] * 5
    status, info, r0 = scripted_decision(resting, positions, max_failed_fraction=0.67)
    assert all(s == [ACT] * 3 for s in status) and info["collision_counts"]["agent"] == 0
    assert info["fault_counts"]["SHUTDOWN"] == 0 and info["fault_events"] == []
    assert r[1] - r0[1] == pytest.approx(-1.0, abs=1e-6) and r[2] == r0[2]         # only the charged run paid, and only once


@pytest.mark.parametrize("n", [12, 24])
def test_the_safety_statistics_of_a_split_decision_are_those_of_the_unsplit_one(n):
    """The default stack (CBF on) on a crowd: how often the filter had to act, and how often its QP was feasible, do not
    depend on whether the decision ran as one call or as several."""
    def stats(breakdown):
        env = make_env(n, spawn_mode="clustered",
                       fault_config=FaultConfig(enabled=True, collision_breakdown=breakdown, impact_threshold=1e9))
        obs, info = env.reset(seed=n)
        rng = np.random.default_rng(n)
        out = []
        for _ in range(6):
            obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
            out.append(info["execution"])
        return out

    one, split = stats(False), stats(True)
    assert max(s["safety_modified_fraction"] for s in one) > 0.05                    # the filter really acted
    for a, b in zip(one, split):
        assert a["backend"] == b["backend"] and a.keys() == b.keys()
        for key in a.keys() - {"backend"}:
            assert a[key] == pytest.approx(b[key], abs=1e-6), key


@pytest.mark.parametrize("micro", [0, 1, 2, 5])
def test_a_split_decision_runs_exactly_the_micro_steps_asked_for(micro):
    env = scene([(10, 10), (12, 10), (40, 20)], max_travel_per_decision=micro, execution_config=UNGUARDED,
                fault_config=FaultConfig(enabled=True, collision_breakdown=True, impact_threshold=1e9))
    log = spy_run(env)
    goals = stay(env)
    goals[0] = flat(20, 10)
    obs, r, te, tr, info = env.step(goals)
    assert sum(res.cell_trace.shape[0] for res in log) == micro and len(log) == max(1, micro)   # robots 2 cells apart
    assert env.agent_positions[0, 0] >= 10 and np.isfinite(r).all()
    assert (info["execution"]["mean_speed"] > 0.0) == (micro > 0)
    assert np.array_equal(env.agent_positions[1:], [[12, 10], [40, 20]])                       # the others rest


@pytest.mark.parametrize("micro", [1, 3, 7])
def test_the_status_vector_and_the_micro_step_count_reach_the_executor(micro):
    env = scene([(5, 4), (20, 10), (40, 20)], max_travel_per_decision=micro, fault_config=FaultConfig(enabled=True))
    env.inject_fault(0, "shutdown")
    env.inject_fault(1, "actuator")
    log = spy_run(env)
    seen = []
    orig = env._executor.run

    def run(paths, n_micro_steps, status=None):
        seen.append((n_micro_steps, np.array(status)))
        return orig(paths, n_micro_steps, status)

    env._executor.run = run
    goals = stay(env)
    goals[2] = flat(30, 20)
    env.step(goals)
    assert len(seen) == 1 and seen[0][0] == micro and seen[0][1].tolist() == [SHUT, ACT_FAIL, ACT]
    assert log[0].cell_trace.shape == (micro, 3, 2)
    assert (log[0].cell_trace[:, :2] == env.agent_positions[:2]).all()   # the two failed robots never left their cells


def test_a_live_robot_on_the_cell_of_a_wreck_is_not_blocked_by_it():
    """Two robots can be a barrier radius apart and still round to one cell (opposite corners). The overlay must not cover
    the cell of a live agent, or its mask would shrink to that cell for as long as it stays."""
    env = scene([(20, 10), (20, 10)], fault_config=FaultConfig(enabled=True))
    ex = env._executor
    ex.pos = np.array([[19.55, 9.6], [20.45, 10.45]])                     # 1.2 cells apart, both round to (20, 10)
    ex.cell_positions = np.array([[20, 10], [20, 10]], dtype=np.int32)
    env.inject_fault(1, "shutdown")
    assert env.dyn_occupied[10, 20]
    version = env._plan_version
    d = env._ensure_derived()
    assert d.planning[10, 20] == FREE and int(d.masks[0].sum()) > 100     # the live agent can go anywhere reachable
    assert d.masks[1].sum() == 1                                          # the wreck itself is pinned
    goals = stay(env)
    goals[0] = flat(27, 10)
    obs, r, te, tr, info = env.step(goals)
    assert tuple(env.agent_positions[0]) != (20, 10) and env.agent_positions[0, 0] > 21     # it got away
    assert info["execution"]["agent_hits"] == 0 and np.array_equal(env.agent_positions[1], [20, 10])
    assert env._plan_version > version
    assert env._ensure_derived().planning[10, 20] == OCC                  # once it left, the wreck blocks its cell again


# --------------------------------------------------------------------------------------------- planner cache version
def test_plan_version_moves_with_the_known_map_and_the_overlay_only():
    env = scene([(12, 10), (30, 20)], known=False, fault_config=FaultConfig(enabled=True))
    env._ensure_derived()
    v = env._plan_version
    env.get_action_masks()
    env._ensure_derived()
    assert env._plan_version == v                                         # nothing changed
    env.agent_positions[0] = [13, 10]                                     # a move alone leaves the planning grid alone
    env._executor.reset(env.agent_positions)
    env._ensure_derived()
    assert env._plan_version == v
    env.global_map[10, 30] = FREE                                         # the known map changed
    env._ensure_derived()
    assert env._plan_version == v + 1
    env.inject_fault(1, "shutdown")                                       # the overlay changed
    env._ensure_derived()
    assert env._plan_version == v + 2


def test_a_caching_planner_sees_a_changed_known_map():
    """Flow-field paths are cached per ``(goal, costmap, version)``; a door that opens in the known map must be used."""
    env = scene([(7, 8), (40, 20)], execution_config=dict(global_planner="flow_field"))
    env.global_map[7:10, 10] = OCC                                        # the thin wall x = 10 is known and closed
    d = env._ensure_derived()
    valid = np.array([True, False])
    goal = np.array([[13, 8], [40, 20]])
    _, closed = env._plan_decision(valid, goal, d)
    env.global_map[8, 10] = FREE                                          # ... and a door opens
    d = env._ensure_derived()
    _, opened = env._plan_decision(valid, goal, d)
    assert (opened[0], closed[0]) == (7, 11)                              # straight through the door against the detour by row 10


# ------------------------------------------------------------------------------------------------------ determinism
def rollout(seed, decisions=6, n=6, **kw):
    env = make_env(n, **kw)
    obs, info = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    trace = []
    for _ in range(decisions):
        obs, r, te, tr, info = env.step(valid_actions(info["action_mask"], rng))
        trace.append((env.agent_positions.copy(), r.copy(), env._executor.positions.copy(), obs.sum()))
    return trace


def same(a, b):
    return all(np.array_equal(x[0], y[0]) and np.array_equal(x[1], y[1]) and np.array_equal(x[2], y[2]) and x[3] == y[3]
               for x, y in zip(a, b))


@pytest.mark.parametrize("cfg", [None, {"global_planner": "rrt"}, {"local_planner": "dwa", "controller": "diffusion"}],
                         ids=["default", "rrt", "dwa-diffusion"])
def test_an_episode_is_a_function_of_its_seed(cfg):
    a, b, c = rollout(5, execution_config=cfg), rollout(5, execution_config=cfg), rollout(6, execution_config=cfg)
    assert same(a, b)
    assert not same(a, c)


@pytest.mark.parametrize(
    "kw",
    [{}, dict(spawn_mode="clustered", execution_config=UNGUARDED,
              fault_config=FaultConfig(enabled=True, collision_breakdown=True, max_failed_fraction=0.9))],
    ids=["default", "split-decisions"],
)
def test_results_do_not_depend_on_the_thread_count(kw):
    """One thread against four (the module fixture runs the rest of the file on two, so the pool size is asked from numba's
    configuration, not from the current setting)."""
    pool = numba.config.NUMBA_NUM_THREADS
    if pool < 2:
        pytest.skip("the numba pool has a single thread")
    saved = numba.get_num_threads()
    try:
        results = []
        for threads in (1, min(4, pool)):
            numba.set_num_threads(threads)
            assert numba.get_num_threads() == threads
            results.append(rollout(7, n=8, **kw))
        assert same(*results)
    finally:
        numba.set_num_threads(saved)


def test_no_warnings_from_the_default_stack():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        run_episode(make_env(4), decisions=3, seed=0)
