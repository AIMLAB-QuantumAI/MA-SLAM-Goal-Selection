"""The benchmark script (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 5) and the speed-ups that came out of it (docs/large_scale/REPORT_SCALE_BENCHMARK.md).

The script is run as a subprocess with a tiny protocol (1 tile, a few steps): exit code, printed tables, the ``--json``
file, the skipped map configuration and the promise that nothing else is written are checked. The optimisations are
checked against plain references on random inputs: what a faster kernel returns must be what the slow, obvious version
returns, whatever the thread count, and a recycled observation buffer must never overwrite an observation the caller
still holds.
"""
import importlib.util
import json
import os
import subprocess
import sys
from collections import deque
from pathlib import Path

import numba
import numpy as np
import pytest

from env import MultiAgentExplorationEnv, _path_cells, _path_cells_many
from planners.types import Path as PlanPath
from sim2d import fields, kernels

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "bench_env_fps.py"
UNKNOWN, FREE, OCC = 0, 1, -1


def _load_script():
    spec = importlib.util.spec_from_file_location("bench_env_fps_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BENCH = _load_script()


# ---------------------------------------------------------------------------------------------------------------------
# the script as a subprocess
# ---------------------------------------------------------------------------------------------------------------------

def _watched_state():
    """What a stray write of the script would change: the owner's output folders (names, sizes, mtimes), the file names of
    the repository root and of ``scripts/`` (the sources there are edited by other work and are compared by name only)."""
    state = {}
    for folder in ("runs", "logs", "checkpoints", "outputs", "visualizations"):
        for path in (ROOT / folder).rglob("*"):
            if path.is_file():
                st = path.stat()
                state[str(path.relative_to(ROOT))] = (st.st_size, st.st_mtime_ns)
    state["<root>"] = sorted(p.name for p in ROOT.iterdir() if p.is_file())
    state["<scripts>"] = sorted(p.name for p in (ROOT / "scripts").iterdir() if p.is_file())
    return state


@pytest.fixture(scope="module")
def script_run(tmp_path_factory):
    base = tmp_path_factory.mktemp("bench")
    cwd = base / "cwd"
    cwd.mkdir()
    out = base / "results" / "bench.json"  # the parent does not exist yet: the script creates it
    before = _watched_state()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    args = [
        sys.executable, "-B", str(SCRIPT), "--agents", "4", "16", "128", "--map-tiles", "1x1", "--obs-modes", "map", "local",
        "--execution-mode", "grid", "kinematic", "--steps", "3", "--warmup", "1", "--seed", "3", "--threads", "2",
        "--legacy-compare", "--legacy-repeats", "1", "--json", str(out),
    ]
    proc = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=170)
    return {"proc": proc, "out": out, "base": base, "cwd": cwd, "before": before, "after": _watched_state()}


def test_script_exits_zero_and_prints_the_tables(script_run):
    proc = script_run["proc"]
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    out = proc.stdout
    for text in ("Environment", "cpu:", "numba_threads: 2", "Throughput", "env step/s", "agent step/s",
                 "Stage time per step", "Parts of the masks stage", "against the legacy environment"):
        assert text in out, text
    # one throughput row per configuration that runs: 2 backends x (map: 4 and 16, local: 4, 16, 128)
    rows = [ln.split() for ln in out.splitlines() if ln.split()[:1] in (["grid"], ["kinematic"]) and "->" in ln]
    assert len(rows) == 2 * 5
    for row in rows:
        assert float(row[7]) > 0.0 and float(row[8]) == pytest.approx(float(row[7]) * int(row[2]), rel=0.02)


def test_map_mode_above_the_agent_limit_is_skipped_with_a_reason_and_the_memory_estimate(script_run):
    out = script_run["proc"].stdout
    assert "skip grid/map/128 agents/50x30" in out and "skip kinematic/map/128 agents/50x30" in out
    assert "limited to 64 agents" in out
    mem = BENCH.map_mode_memory(128, (1, 1))
    assert f"observation {mem['observation'] / 2**20:.1f} MB per step" in out


def test_json_holds_the_results_the_table_shows(script_run):
    payload = json.loads(script_run["out"].read_text(encoding="utf-8"))
    assert payload["schema"] == 1
    assert payload["environment"]["numba_threads"] == 2 and payload["environment"]["numpy"] == np.__version__
    assert payload["protocol"]["steps"] == 3 and payload["protocol"]["warmup"] == 1 and payload["protocol"]["seed"] == 3
    results = payload["results"]
    assert len(results) == 2 * 2 * 3  # backend x obs mode x agent counts, skipped ones included
    ran = [r for r in results if not r.get("skipped")]
    skipped = [r for r in results if r.get("skipped")]
    assert len(ran) == 10 and len(skipped) == 2
    assert all(r["config"]["obs_mode"] == "map" and r["config"]["num_agents"] == 128 and "limited" in r["reason"]
               for r in skipped)
    assert {r["config"]["execution_mode"] for r in ran} == {"grid", "kinematic"}
    for r in ran:
        n = r["config"]["num_agents"]
        assert r["steps"] == 3 and r["num_agents"] == n and r["config"]["map"] == "50x30"
        assert r["min_ms"] <= r["median_ms"] <= r["max_ms"] and r["min_ms"] > 0.0
        assert r["env_steps_per_s"] == pytest.approx(1e3 / r["mean_ms"])
        assert r["agent_steps_per_s"] == pytest.approx(r["env_steps_per_s"] * n)
        assert 0.0 <= r["coverage_start"] <= 1.0 and 0.0 <= r["coverage_end"] <= 1.0
        stages = r["stages_ms"]
        for name in ("masks", "paths", "moves", "lidar", "obs", "reward"):
            assert stages[name] >= 0.0, name
        top = sum(v for k, v in stages.items() if "/" not in k)
        # the timed stages account for the step: never more than it (they are exclusive), and most of it
        assert top <= r["mean_ms"] * 1.02
        assert top >= 0.6 * r["mean_ms"], (top, r["mean_ms"])
        parts = sum(v for k, v in stages.items() if k.startswith("masks/"))
        assert parts <= stages["masks"] * 1.02


def test_json_records_the_legacy_comparison(script_run):
    cmp = json.loads(script_run["out"].read_text(encoding="utf-8"))["legacy_compare"]
    assert cmp["config"] == {"num_agents": 4, "map": "50x30", "obs_mode": "map", "execution_mode": "grid"}
    assert cmp["same_trajectory"] is True  # both environments walked the same episode
    assert cmp["legacy"]["median_ms"] > 0.0 and cmp["current"]["median_ms"] > 0.0
    assert cmp["speedup_median"] == pytest.approx(cmp["legacy"]["median_ms"] / cmp["current"]["median_ms"])


def test_script_writes_nothing_but_the_json_file(script_run):
    assert script_run["out"].exists()
    assert sorted(p.name for p in script_run["cwd"].iterdir()) == []  # nothing relative to the working directory
    assert sorted(p.name for p in script_run["base"].iterdir()) == ["cwd", "results"]
    assert sorted(p.name for p in script_run["out"].parent.iterdir()) == ["bench.json"]
    assert script_run["after"] == script_run["before"]


def test_script_without_json_prints_and_writes_no_file(tmp_path):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "--agents", "2", "--map-tiles", "1x1", "--obs-modes", "local", "--steps", "2",
         "--warmup", "0", "--no-profile", "--threads", "1"],
        cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout[-1500:] + proc.stderr[-1500:]
    assert "Throughput" in proc.stdout and "Stage time per step" not in proc.stdout  # no stage timer, no stage table
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("bad", [["--agents", "0"], ["--agents", "129"], ["--steps", "0"], ["--map-tiles", "5by5"]])
def test_script_rejects_bad_arguments(bad, tmp_path):
    proc = subprocess.run([sys.executable, "-B", str(SCRIPT), *bad], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert proc.returncode != 0
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------------------------------------------------------------
# helpers of the script
# ---------------------------------------------------------------------------------------------------------------------

def test_parse_tiles_and_memory_estimate():
    assert BENCH.parse_tiles("5x5") == (5, 5) and BENCH.parse_tiles("2X3") == (2, 3)
    with pytest.raises(Exception):
        BENCH.parse_tiles("5")
    mem = BENCH.map_mode_memory(128, (5, 5))
    assert mem["observation"] == 128 * 5 * 250 * 150 * 4  # the 96 MB of docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 4
    assert mem["action_mask"] == 128 * 250 * 150 and mem["visit_counts"] == 128 * 250 * 150 * 2


def test_sample_actions_are_valid_and_reproducible_from_the_generator_alone():
    rng = np.random.default_rng(0)
    mask = rng.random((7, 60)) < 0.2
    mask[3] = False  # a row without a valid cell must not crash the sampler
    a = BENCH.sample_actions(mask, np.random.default_rng(5))
    b = BENCH.sample_actions(mask, np.random.default_rng(5))
    assert np.array_equal(a, b) and a.dtype == np.int64
    ok = np.arange(7) != 3
    assert mask[np.flatnonzero(ok), a[ok]].all()
    assert a[3] == 0
    # only the generator handed in is used
    state = np.random.get_state()[1].copy()
    BENCH.sample_actions(mask, np.random.default_rng(1))
    assert np.array_equal(np.random.get_state()[1], state)


def test_run_case_reports_consistent_numbers():
    res = BENCH.run_case(lambda: MultiAgentExplorationEnv(num_agents=3, max_episode_steps=50), steps=4, warmup=2, seed=1)
    assert res["steps"] == 4 and res["num_agents"] == 3
    assert res["agent_steps_per_s"] == pytest.approx(3 * res["env_steps_per_s"])
    assert set(res["stages_ms"]) >= {"masks", "paths", "moves", "lidar", "obs", "reward", "masks/ig"}
    again = BENCH.run_case(lambda: MultiAgentExplorationEnv(num_agents=3, max_episode_steps=50), steps=4, warmup=2, seed=1,
                           profile=False)
    assert "stages_ms" not in again
    assert again["coverage_start"] == res["coverage_start"] and again["coverage_end"] == res["coverage_end"]  # same episode


# ---------------------------------------------------------------------------------------------------------------------
# the optimised kernels against plain references
# ---------------------------------------------------------------------------------------------------------------------

def _random_known_map(rng, h, w, unknown=0.3, wall=0.25):
    grid = rng.choice([FREE, OCC, UNKNOWN], size=(h, w), p=[1 - wall - unknown, wall, unknown]).astype(np.int8)
    return grid


def _reference_local_masks(planning, ig, flow, pos, window, min_gain):
    """Plain python: BFS inside the crop, other agents' cells removed, then the three rules of the docstring."""
    h, w = planning.shape
    half = window // 2
    n = len(pos)
    out = np.zeros((n, window * window), dtype=bool)
    for i in range(n):
        sx, sy = int(pos[i][0]), int(pos[i][1])
        reach = np.zeros((window, window), dtype=bool)
        if 0 <= sx < w and 0 <= sy < h and planning[sy, sx] == FREE:
            reach[half, half] = True
            queue = deque([(half, half)])
            while queue:
                cx, cy = queue.popleft()
                for ddx, ddy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                    nx, ny = cx + ddx, cy + ddy
                    if 0 <= nx < window and 0 <= ny < window and not reach[ny, nx]:
                        mx, my = sx - half + nx, sy - half + ny
                        if 0 <= mx < w and 0 <= my < h and planning[my, mx] == FREE:
                            reach[ny, nx] = True
                            queue.append((nx, ny))
        for j in range(n):
            if j != i:
                dx, dy = int(pos[j][0]) - sx, int(pos[j][1]) - sy
                if abs(dx) <= half and abs(dy) <= half and (dx, dy) != (0, 0):
                    reach[dy + half, dx + half] = False
        primary = [(cy, cx) for cy in range(window) for cx in range(window)
                   if reach[cy, cx] and ig[sy - half + cy, sx - half + cx] >= min_gain]
        if primary:
            for cy, cx in primary:
                out[i, cy * window + cx] = True
            continue
        best, best_val = None, np.float32(np.inf)
        for cy in range(window):
            for cx in range(window):
                if reach[cy, cx]:
                    v = flow[sy - half + cy, sx - half + cx]
                    if v < best_val:
                        best, best_val = (cy, cx), v
        if best is not None and best_val < flow[sy, sx]:
            out[i, best[0] * window + best[1]] = True
        else:
            out[i, half * window + half] = True
    return out


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("window", [3, 9, 33])
def test_local_action_masks_equal_the_plain_reference(seed, window):
    rng = np.random.default_rng(seed)
    h, w = 40, 55
    planning = _random_known_map(rng, h, w, unknown=0.2, wall=0.2)
    ig = rng.integers(0, 4, size=(h, w)).astype(np.int16)
    ig[rng.random((h, w)) < 0.7] = 0  # many cells without gain, so that the frontier rule is used a lot
    frontier = (ig >= 1) & (planning == FREE)
    flow = fields.frontier_flow_field(planning, frontier)
    n = 24
    # agents on free cells, some on the same cell and some close together; a few on non-free cells or in a corner
    free = np.argwhere(planning == FREE)
    pick = free[rng.choice(len(free), n, replace=True)]
    pos = np.stack([pick[:, 1], pick[:, 0]], axis=1).astype(np.int32)
    pos[1] = pos[0]
    pos[2] = pos[0] + (1, 0) if pos[0, 0] + 1 < w else pos[0]
    pos[3] = (0, 0)
    pos[4] = (w - 1, h - 1)
    for min_gain in (1, 2):
        got = kernels.local_action_masks(planning, ig, flow, pos, window, min_gain)
        assert got.dtype == np.bool_ and got.shape == (n, window * window)
        assert np.array_equal(got, _reference_local_masks(planning, ig, flow, pos, window, min_gain))
        assert got.any(axis=1).all()  # every agent always has a valid action


def test_local_action_masks_use_the_smallest_flow_value_first_in_row_major_order():
    planning = np.ones((9, 9), dtype=np.int8)
    ig = np.zeros((9, 9), dtype=np.int16)
    flow = np.full((9, 9), 20.0, dtype=np.float32)
    flow[2, 6] = 3.0
    flow[6, 2] = 3.0  # a tie: the cell that comes first in row-major order wins
    flow[4, 4] = 10.0
    got = kernels.local_action_masks(planning, ig, flow, np.array([[4, 4]], dtype=np.int32), 9, 1)
    assert np.flatnonzero(got[0]).tolist() == [2 * 9 + 6]
    # without a better cell than the agent's own the agent stays
    flow[:] = 5.0
    got = kernels.local_action_masks(planning, ig, flow, np.array([[4, 4]], dtype=np.int32), 9, 1)
    assert np.flatnonzero(got[0]).tolist() == [4 * 9 + 4]


def _reference_map_obs(planning, pos, idx, norm):
    n = len(pos)
    h, w = planning.shape
    obs = np.zeros((n, 5, h, w), dtype=np.float32)
    obs[:, 0] = planning == OCC
    obs[:, 1] = planning == FREE
    for i in range(n):
        obs[i, 2, pos[i, 1], pos[i, 0]] = 1.0
        for j in idx[i]:
            if 0 <= j < n and j != i:
                obs[i, 3, pos[j, 1], pos[j, 0]] = 1.0
    obs[:, 4] = norm[:, None, None]
    return obs


@pytest.mark.parametrize("n,h,w", [(1, 5, 7), (6, 30, 50), (13, 41, 23)])
def test_build_map_obs_equals_the_reference_and_overwrites_a_dirty_buffer(n, h, w):
    rng = np.random.default_rng(n)
    planning = _random_known_map(rng, h, w)
    pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)
    idx = rng.integers(-1, n + 2, size=(n, 5)).astype(np.int32)  # includes -1, the agent itself and out-of-range entries
    norm = (np.arange(n) / max(1, n - 1)).astype(np.float32)
    dirty = np.full((n, 5, h, w), np.nan, dtype=np.float32)
    got = kernels.build_map_obs(planning, pos, idx, norm, out=dirty)
    assert got is dirty
    assert np.array_equal(got, _reference_map_obs(planning, pos, idx, norm))
    assert np.array_equal(kernels.build_map_obs(planning, pos, idx, norm), got)


def test_build_local_obs_overwrites_a_dirty_buffer():
    rng = np.random.default_rng(3)
    n, h, w, win = 9, 30, 40, 11
    known = _random_known_map(rng, h, w)
    overlay = rng.random((h, w)) < 0.05
    pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)
    idx = np.tile(np.arange(n, dtype=np.int32), (n, 1))
    norm = np.linspace(0, 1, n).astype(np.float32)
    fresh = kernels.build_local_obs(known, overlay, pos, win, idx, norm)
    dirty = np.full((n, 5, win, win), 7.0, dtype=np.float32)
    got = kernels.build_local_obs(known, overlay, pos, win, idx, norm, out=dirty)
    assert got is dirty and np.array_equal(got, fresh)
    half = win // 2
    for i in range(n):  # spot check the semantics against the definition
        for cy in range(win):
            for cx in range(win):
                gx, gy = pos[i, 0] + cx - half, pos[i, 1] + cy - half
                inside = 0 <= gx < w and 0 <= gy < h
                obstacle = (not inside) or overlay[gy, gx] or known[gy, gx] == OCC
                assert fresh[i, 0, cy, cx] == float(obstacle)
                assert fresh[i, 1, cy, cx] == float(inside and not obstacle and known[gy, gx] == FREE)
    with pytest.raises(ValueError):
        kernels.build_local_obs(known, overlay, pos, win, idx, norm, out=np.zeros((n, 5, win, win), dtype=np.float64))


def test_kernels_give_the_same_result_with_one_and_with_several_threads():
    rng = np.random.default_rng(11)
    h, w, n = 40, 60, 40
    planning = _random_known_map(rng, h, w, unknown=0.1, wall=0.15)
    ig = rng.integers(0, 3, size=(h, w)).astype(np.int16)
    flow = fields.frontier_flow_field(planning, ig >= 1)
    free = np.argwhere(planning == FREE)
    pick = free[rng.choice(len(free), n, replace=False)]
    pos = np.stack([pick[:, 1], pick[:, 0]], axis=1).astype(np.int32)
    goals = free[rng.choice(len(free), n)][:, ::-1].astype(np.int32)
    idx = np.tile(np.arange(n, dtype=np.int32), (n, 1))
    norm = np.linspace(0, 1, n).astype(np.float32)

    def run():
        paths, lengths = fields.batch_astar(pos, goals, planning)
        return (kernels.local_action_masks(planning, ig, flow, pos, 15, 1), kernels.build_map_obs(planning, pos, idx, norm),
                kernels.build_local_obs(planning, np.zeros((h, w), dtype=bool), pos, 15, idx, norm), paths, lengths)

    launch = numba.get_num_threads()
    try:
        numba.set_num_threads(1)
        single = run()
        numba.set_num_threads(min(3, numba.config.NUMBA_NUM_THREADS))
        several = run()
    finally:
        numba.set_num_threads(launch)
    for a, b in zip(single, several):
        assert np.array_equal(a, b)


def test_batch_astar_with_reused_scratch_equals_independent_searches():
    rng = np.random.default_rng(5)
    h, w = 36, 48
    grid = np.where(rng.random((h, w)) < 0.22, OCC, FREE).astype(np.int8)
    grid[:, 30] = OCC  # a wall: pairs across it fail, which leaves an aborted search behind on the shared scratch
    free = np.argwhere(grid == FREE)
    n = 90  # far more searches than scratch sets
    a = free[rng.choice(len(free), n)][:, ::-1].astype(np.int32)
    b = free[rng.choice(len(free), n)][:, ::-1].astype(np.int32)
    b[5] = a[5]
    paths, lengths = fields.batch_astar(a, b, grid)
    assert (lengths == 0).any() and (lengths > 1).any()
    for i in range(n):
        ref = fields.astar_path(int(a[i, 0]), int(a[i, 1]), int(b[i, 0]), int(b[i, 1]), grid)
        assert lengths[i] == len(ref)
        assert np.array_equal(paths[i, :lengths[i]], ref)
        assert (paths[i, lengths[i]:] == -1).all()


# ---------------------------------------------------------------------------------------------------------------------
# observation buffers, the stage timer and the batched path length
# ---------------------------------------------------------------------------------------------------------------------

def _big_map_env(n=16, **kw):
    """5x5 tiles with map observations: the observation is 12 MB, above the size at which buffers are recycled."""
    return MultiAgentExplorationEnv(num_agents=n, map_tiles=(5, 5), obs_mode="map", max_episode_steps=500, **kw)


def _first_valid(info):
    return np.array([np.flatnonzero(m)[0] for m in info["action_mask"]], dtype=np.int64)


def _obs_reference(env):
    d = env._ensure_derived()
    n = env.num_agents
    idx = env._all_neighbor_idx(d.status)
    return _reference_map_obs(d.planning, env.agent_positions, idx, (np.arange(n) / max(1, n - 1)).astype(np.float32))


def test_observation_buffers_are_recycled_when_the_caller_lets_go_of_them():
    env = _big_map_env()
    obs, info = env.reset(seed=0)
    assert obs.nbytes >= 4 << 20
    pointers = {obs.ctypes.data}
    for _ in range(8):
        obs, _, _, _, info = env.step(_first_valid(info))
        pointers.add(obs.ctypes.data)
        assert np.array_equal(obs, _obs_reference(env))  # a recycled buffer holds exactly the fresh observation
    assert len(pointers) == 2  # two buffers alternate


def test_a_held_observation_is_never_overwritten():
    env = _big_map_env(n=16)
    obs, info = env.reset(seed=1)
    held, copies = [obs], [obs.copy()]
    view = obs[3]  # a view keeps the buffer alive as well
    view_copy = view.copy()
    for _ in range(6):
        obs, _, _, _, info = env.step(_first_valid(info))
        held.append(obs)
        copies.append(obs.copy())
    assert len({o.ctypes.data for o in held}) == len(held)  # every observation still has its own memory
    for o, c in zip(held, copies):
        assert np.array_equal(o, c)
    assert np.array_equal(view, view_copy)
    assert not np.array_equal(held[0], held[-1])  # and they are different observations, not one shared array


def test_small_observations_are_plain_allocations():
    env = MultiAgentExplorationEnv(num_agents=4)  # 120 kB
    obs, info = env.reset(seed=0)
    first = obs
    obs2, *_ = env.step(_first_valid(info))
    assert obs2 is not first and env._obs_pool == []


def test_stage_timer_is_off_by_default_and_does_not_change_the_episode():
    plain = MultiAgentExplorationEnv(num_agents=6, obs_mode="local", map_tiles=(2, 1), max_episode_steps=30)
    timed = MultiAgentExplorationEnv(num_agents=6, obs_mode="local", map_tiles=(2, 1), max_episode_steps=30)
    assert plain.profile is None and plain.stage_times == {}
    timed.profile = {}
    o1, i1 = plain.reset(seed=4)
    o2, i2 = timed.reset(seed=4)
    for _ in range(6):
        a = _first_valid(i1)
        o1, r1, t1, u1, i1 = plain.step(a)
        o2, r2, t2, u2, i2 = timed.step(a)
        assert np.array_equal(o1, o2) and np.array_equal(r1, r2) and t1 == t2 and u1 == u2
        assert np.array_equal(i1["action_mask"], i2["action_mask"])
    assert plain.profile is None and plain.stage_times == {}
    assert set(timed.profile) >= {"faults", "masks", "paths", "moves", "lidar", "reward", "info", "obs",
                                  "masks/planning", "masks/ig", "masks/flow", "masks/reach", "masks/knn_aux"}
    assert all(v >= 0.0 for v in timed.profile.values())
    timed.clear_stage_times()
    assert timed.profile == {} and timed.stage_times == {}


def _random_plan_path(rng):
    kind = rng.integers(0, 4)
    if kind == 0:
        return PlanPath.failure(start=(1, 2), reason="test")
    if kind == 1:
        return PlanPath(np.zeros((0, 2)), success=True)
    if kind == 2:
        return PlanPath(rng.integers(0, 50, size=(1, 2)).astype(float), success=True)
    steps = rng.integers(2, 60)
    if rng.random() < 0.5:  # a 4-connected grid path
        moves = np.array([(0, 1), (1, 0), (0, -1), (-1, 0)])[rng.integers(0, 4, size=steps - 1)]
        pts = np.vstack([[10.0, 10.0], 10.0 + np.cumsum(moves, axis=0)])
    else:  # a sparse way-point path with arbitrary lengths
        pts = np.cumsum(rng.normal(scale=4.0, size=(steps, 2)), axis=0)
    return PlanPath(pts, success=True)


def test_path_cells_many_equals_the_per_path_function():
    rng = np.random.default_rng(2)
    paths = [_random_plan_path(rng) for _ in range(200)]
    got = _path_cells_many(paths)
    assert got.dtype == np.int32
    assert got.tolist() == [_path_cells(p) for p in paths]
    assert _path_cells_many([]).shape == (0,)
    assert _path_cells_many([PlanPath.failure(reason="x")]).tolist() == [0]
