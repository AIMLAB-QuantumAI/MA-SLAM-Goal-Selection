"""Where an agent may start: the contract of ``MultiAgentExplorationEnv._spawn_agents`` for spawn_mode 'random' / 'clustered'.

Contract (checked over map tilings, map seeds, agent counts, both modes and many episode seeds):

1. every start cell is inside the map, free in ``gt_map`` (indexed ``[y, x]``) and never on the outer wall;
2. no two agents share a start cell, also after repeated ``reset()`` and ``reset(seed=...)``;
3. all agents start in one 4-connected free region (the largest one), so nobody starts in a sealed pocket;
4. more agents than free cells, or an unknown ``spawn_mode``, is an error and never a silent fallback;
5. 'clustered' keeps the agents inside one tile (not on both sides of a two-cell-thick seam wall);
6. the default path (single 50x30 tile, odd tile grids) is bit-for-bit the legacy one: same cells, same generator draws.

Tests of a contract the code violates are ``xfail(strict=True)`` with the finding id as reason (S1 unknown spawn_mode is
silently 'random', S2 too many agents with 'clustered' leaves stale cells, S3 pocket spawn, S4 cluster straddles a seam), so
they fail loudly once the fix lands. Nothing here steps the environment except the reset-state tests at the end.

Speed: most checks call ``gym.Env.reset(env, seed=s)`` and ``env._spawn_agents()``, which is exactly what ``reset`` does
before it spawns (``test_spawn_only_helper_matches_reset`` pins that), instead of a full reset with lidar and masks.
"""
import importlib.util
import sys
from collections import deque
from pathlib import Path

import gymnasium as gym
import numpy as np
import pytest

from env import MultiAgentExplorationEnv
from sim2d.faults import FaultConfig
from sim2d.maps import MapConfig, build_map

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from nb_settings import MAX_AGENTS, SPAWN_MODES, TrainSettings  # noqa: E402

OCC = -1
BASE_W, BASE_H = 50, 30
MODES = ("random", "clustered")
COUNTS = (1, 4, 16, 64, 128)
SEEDS = tuple(range(12))

# (id, tiles, MapConfig or None). The notebook only ever builds the default map of a tiling (map seed 0); the other rows
# pin other maps through MapConfig.seed / tile_transform="flip" and one build without the connectivity repair.
MAPS = {
    "1x1": ((1, 1), None),
    "2x1": ((2, 1), None),
    "1x2": ((1, 2), None),
    "2x2": ((2, 2), None),
    "5x5": ((5, 5), None),
    "2x2_flip_s3": ((2, 2), dict(tile_transform="flip", seed=3)),
    "5x5_flip_s7": ((5, 5), dict(tile_transform="flip", seed=7)),
    "3x2_norepair_s5": ((3, 2), dict(seed=5, ensure_single_component=False)),
}
_ENVS: dict = {}
_LABELS: dict = {}


def make_env(map_id: str, n: int, mode: str) -> MultiAgentExplorationEnv:
    """Cached environment (spawn-only tests never change it). Large maps use the local observation like the notebook."""
    key = (map_id, n, mode)
    if key not in _ENVS:
        tiles, cfg = MAPS[map_id]
        kwargs = dict(num_agents=n, spawn_mode=mode)
        if tiles != (1, 1):
            kwargs.update(map_tiles=tiles, obs_mode="local", local_window=33)
            if cfg is not None:
                kwargs["map_config"] = MapConfig(**cfg)
        _ENVS[key] = MultiAgentExplorationEnv(**kwargs)
    return _ENVS[key]


def spawn_only(env, seed=None) -> np.ndarray:
    """Positions ``reset(seed=seed)`` would give: seed the generator, then run the spawn step."""
    gym.Env.reset(env, seed=seed)
    env._spawn_agents()
    return env.agent_positions.copy()


def label_free(gt: np.ndarray) -> tuple:
    """Independent 4-connected labelling of the free cells: ``(labels[H, W], sizes list)``, label 0 = wall."""
    h, w = gt.shape
    labels = np.zeros((h, w), dtype=np.int32)
    sizes = []
    for y0 in range(h):
        for x0 in range(w):
            if gt[y0, x0] == OCC or labels[y0, x0]:
                continue
            k = len(sizes) + 1
            labels[y0, x0] = k
            queue, count = deque([(y0, x0)]), 1
            while queue:
                y, x = queue.popleft()
                for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                    if 0 <= ny < h and 0 <= nx < w and gt[ny, nx] != OCC and not labels[ny, nx]:
                        labels[ny, nx] = k
                        queue.append((ny, nx))
                        count += 1
            sizes.append(count)
    return labels, sizes


def components(map_id: str) -> tuple:
    if map_id not in _LABELS:
        _LABELS[map_id] = label_free(make_env(map_id, 1, "random").gt_map)
    return _LABELS[map_id]


def check_cells(env, pos, label=""):
    n = env.num_agents
    assert pos.shape == (n, 2) and pos.dtype == np.int32, label
    x, y = pos[:, 0], pos[:, 1]
    assert ((x >= 0) & (x < env.map_width) & (y >= 0) & (y < env.map_height)).all(), f"{label}: outside the map"
    assert ((x >= 1) & (x <= env.map_width - 2) & (y >= 1) & (y <= env.map_height - 2)).all(), f"{label}: on the outer ring"
    assert (env.gt_map[y, x] != OCC).all(), f"{label}: inside a wall"  # gt_map is indexed [y, x]
    assert len({(int(a), int(b)) for a, b in pos}) == n, f"{label}: two agents on one cell"


# ---------------------------------------------------------------------------------------------------------------------
# 1 + 2: free, in bounds, distinct, x/y order
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("map_id", MAPS)
def test_map_has_a_closed_outer_wall(map_id):
    gt = make_env(map_id, 1, "random").gt_map
    assert (gt[0, :] == OCC).all() and (gt[-1, :] == OCC).all() and (gt[:, 0] == OCC).all() and (gt[:, -1] == OCC).all()


@pytest.mark.parametrize("n", COUNTS)
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("map_id", MAPS)
def test_start_cells_are_free_inside_the_map_and_distinct(map_id, mode, n):
    env = make_env(map_id, n, mode)
    for seed in SEEDS:
        check_cells(env, spawn_only(env, seed), f"{map_id} {mode} n={n} seed={seed}")


def test_x_is_the_column_and_y_the_row_on_a_wide_map():
    env = make_env("2x1", 128, "random")  # 99 wide, 30 high: swapping the axes would leave the map or hit walls
    pos = spawn_only(env, 0)
    assert env.map_width == 99 and env.map_height == 30
    assert pos[:, 0].max() >= BASE_H, "x never exceeds the map height: axes look swapped or the right half is unused"
    assert pos[:, 0].max() < 99 and pos[:, 1].max() < 30
    assert (env.gt_map[pos[:, 1], pos[:, 0]] != OCC).all()


def test_start_cells_never_change_the_map():
    env = make_env("2x2", 16, "random")
    before = env.gt_map.copy()
    for seed in SEEDS:
        spawn_only(env, seed)
    assert np.array_equal(env.gt_map, before)


# repeated reset() / reset(seed=...)
@pytest.mark.parametrize("mode", MODES)
def test_repeated_spawns_stay_valid_and_reseeding_reproduces(mode):
    env = make_env("2x2", 64, mode)
    first = spawn_only(env, 3)
    seen = set()
    for _ in range(25):  # what reset() without a seed does: keep drawing from the same generator
        env._spawn_agents()
        pos = env.agent_positions.copy()
        check_cells(env, pos, f"{mode} repeated spawn")
        seen.add(pos.tobytes())
    assert np.array_equal(spawn_only(env, 3), first)
    if mode == "random":
        assert len(seen) > 20, "an unseeded reset should draw new cells"
    else:
        assert len(seen) == 1, "'clustered' does not depend on the generator"


def test_spawn_only_helper_matches_reset():
    env = MultiAgentExplorationEnv(num_agents=8, spawn_mode="random")
    for seed in (0, 5):
        env.reset(seed=seed)
        assert np.array_equal(env.agent_positions, spawn_only(env, seed))


@pytest.mark.parametrize("mode", MODES)
def test_real_resets_repeat_and_reseed(mode):
    env = MultiAgentExplorationEnv(num_agents=16, spawn_mode=mode)
    env.reset(seed=1)
    check_cells(env, env.agent_positions, "reset(seed=1)")
    a = env.agent_positions.copy()
    env.reset()
    check_cells(env, env.agent_positions, "reset()")
    b = env.agent_positions.copy()
    env.reset(seed=1)
    assert np.array_equal(env.agent_positions, a)
    assert np.array_equal(a, b) if mode == "clustered" else not np.array_equal(a, b)


# ---------------------------------------------------------------------------------------------------------------------
# 3: connectivity
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("map_id", MAPS)
def test_every_shipped_map_is_one_free_component(map_id):
    """Why the pocket defect (S3) cannot show on a real map: doors and the repair join every free cell to one region."""
    assert len(components(map_id)[1]) == 1


@pytest.mark.parametrize("tiles", [(2, 2), (3, 2), (5, 5)])
def test_the_map_builder_leaves_no_pocket_even_without_the_repair(tiles):
    """Why S3 is latent: with ``ensure_single_component=False`` the doors alone already join every tile (base tile, flips,
    door widths and counts), so no map the env can build has a sealed pocket. If this fails, S3 stops being latent."""
    for tile_transform in ("none", "flip"):
        for door_width in (1, 2, 5):
            for doors in (2, 4):
                for seed in range(3):
                    cfg = MapConfig(doors_vertical_seam=doors, doors_horizontal_seam=doors, door_width=door_width,
                                    tile_transform=tile_transform, seed=seed, ensure_single_component=False)
                    gt = build_map(tiles=tiles, config=cfg).gt_map
                    assert len(label_free(gt)[1]) == 1, (tiles, tile_transform, door_width, doors, seed)
                    assert (gt[0, :] == OCC).all() and (gt[-1, :] == OCC).all() and (gt[:, 0] == OCC).all() and (gt[:, -1] == OCC).all()


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("map_id", MAPS)
def test_all_agents_start_in_the_largest_free_region(map_id, mode):
    labels, sizes = components(map_id)
    largest = int(np.argmax(sizes)) + 1
    env = make_env(map_id, 128, mode)
    for seed in SEEDS[:4]:
        pos = spawn_only(env, seed)
        assert (labels[pos[:, 1], pos[:, 0]] == largest).all(), f"{map_id} {mode} seed={seed}"


def sealed_pocket_env(mode, n, around):
    """Legacy map with a sealed 3x3 free pocket carved into a solid block centred on ``around = (x, y)``."""
    env = MultiAgentExplorationEnv(num_agents=n, spawn_mode=mode)
    cx, cy = around
    env.gt_map[cy - 3:cy + 4, cx - 3:cx + 4] = OCC
    env.gt_map[cy - 1:cy + 2, cx - 1:cx + 2] = 0
    labels, sizes = label_free(env.gt_map)
    assert len(sizes) == 2 and sorted(sizes)[0] == 9
    return env, labels, int(np.argmax(sizes)) + 1


@pytest.mark.xfail(strict=True, reason="S3: random spawn draws from every free cell, including sealed pockets")
def test_random_spawn_never_uses_a_sealed_pocket():
    env, labels, largest = sealed_pocket_env("random", 64, (6, 21))
    for seed in range(30):
        pos = spawn_only(env, seed)
        assert (labels[pos[:, 1], pos[:, 0]] == largest).all(), f"seed {seed}"


@pytest.mark.xfail(strict=True, reason="S3: clustered spawn takes the free cells nearest to the centre, pocket or not")
def test_clustered_spawn_never_uses_a_sealed_pocket():
    env, labels, largest = sealed_pocket_env("clustered", 4, (25, 15))
    pos = spawn_only(env, 0)
    assert (labels[pos[:, 1], pos[:, 0]] == largest).all()


# ---------------------------------------------------------------------------------------------------------------------
# 4: counts and mode names
# ---------------------------------------------------------------------------------------------------------------------
def few_free_cells_env(mode, n=10, free=6):
    env = MultiAgentExplorationEnv(num_agents=n, spawn_mode=mode)
    keep = np.argwhere(env.gt_map != OCC)[:free]
    env.gt_map[:] = OCC
    env.gt_map[keep[:, 0], keep[:, 1]] = 0
    return env


@pytest.mark.parametrize("mode", [
    "random",
    pytest.param("clustered", marks=pytest.mark.xfail(strict=True, reason="S2: clustered silently keeps stale cells, "
                                                                          "e.g. (0, 0) = outer wall, for the surplus agents")),
])
def test_more_agents_than_free_cells_is_an_error(mode):
    env = few_free_cells_env(mode)
    env.agent_positions[:] = 0  # what a fresh env holds before its first reset
    with pytest.raises(ValueError):
        spawn_only(env, 0)


def test_supported_configurations_always_have_enough_free_cells():
    """The count limit cannot bite today: the smallest map (one tile) has far more free cells than MAX_AGENTS."""
    smallest = int((make_env("1x1", 1, "random").gt_map != OCC).sum())
    assert smallest >= 4 * MAX_AGENTS
    for n in (MAX_AGENTS, 1):
        assert make_env("1x1", n, "clustered").num_agents == n
    with pytest.raises(ValueError):
        MultiAgentExplorationEnv(num_agents=MAX_AGENTS + 1)


@pytest.mark.xfail(strict=True, reason="S1: the env has no spawn_mode check, an unknown name is treated as 'random'")
@pytest.mark.parametrize("bad", ["cluster", "Clustered", "grid", "", None, 3])
def test_unknown_spawn_mode_is_rejected_by_the_env(bad):
    with pytest.raises(ValueError):
        MultiAgentExplorationEnv(num_agents=4, spawn_mode=bad)


@pytest.mark.parametrize("bad", ["cluster", "Clustered", "grid", "", "RANDOM"])
def test_unknown_spawn_mode_is_rejected_by_train_settings(bad):
    with pytest.raises(ValueError, match="spawn_mode"):
        TrainSettings(spawn_mode=bad).validate()


@pytest.mark.parametrize("good", SPAWN_MODES)
def test_known_spawn_modes_pass_train_settings(good):
    assert TrainSettings(spawn_mode=good).validate().spawn_mode == good
    assert tuple(sorted(SPAWN_MODES)) == tuple(sorted(MODES))


# ---------------------------------------------------------------------------------------------------------------------
# 5: clustered stays in one tile
# ---------------------------------------------------------------------------------------------------------------------
# (tiles, n) pairs whose cluster straddles a seam today: the map centre of an even tile count lies exactly on the one-cell
# seam wall, so the nearest free cells are symmetric on both sides for every n (independent of the argsort tie order)
KNOWN_SPLIT = {("2x1", 4), ("2x1", 16), ("2x1", 64), ("2x1", 128), ("1x2", 4), ("1x2", 16), ("1x2", 64), ("1x2", 128),
               ("2x2", 4), ("2x2", 16), ("2x2", 64), ("2x2", 128)}


def _tile_param(map_id, n):
    marks = [pytest.mark.xfail(strict=True, reason="S4: the cluster is centred on a seam wall of an even tile grid")] \
        if (map_id, n) in KNOWN_SPLIT else []
    return pytest.param(map_id, n, marks=marks, id=f"{map_id}-n{n}")


@pytest.mark.parametrize("map_id,n", [_tile_param(m, n) for m in ("1x1", "2x1", "1x2", "2x2", "5x5") for n in COUNTS[1:]])
def test_clustered_agents_share_one_tile(map_id, n):
    env = make_env(map_id, n, "clustered")
    pos = spawn_only(env, 0)
    tiles = {(int(x) // (BASE_W - 1), int(y) // (BASE_H - 1)) for x, y in pos}
    assert len(tiles) == 1, f"agents spread over tiles {sorted(tiles)}"


# ---------------------------------------------------------------------------------------------------------------------
# 6: the default path is the legacy one (cells and generator draws)
# ---------------------------------------------------------------------------------------------------------------------
def legacy_cells(env, seed, mode):
    free_y, free_x = np.where(env.gt_map != OCC)
    free = np.stack([free_x, free_y], axis=1)
    n = env.num_agents
    rng = np.random.default_rng(seed)
    if mode == "clustered":
        center = np.array([env.map_width // 2, env.map_height // 2], dtype=np.int32)
        order = np.argsort(np.sum((free - center) ** 2, axis=1))
        return free[order[:n]], rng
    return free[rng.choice(len(free), n, replace=False)], rng


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("n", (1, 4, 16, 128))
@pytest.mark.parametrize("map_id", ("1x1", "5x5"))
def test_default_path_reproduces_the_legacy_cells_and_draws(map_id, n, mode):
    """Random: one ``choice(len(free), n, replace=False)`` from the seeded generator and nothing else. Clustered: the n cells
    nearest to (width // 2, height // 2), no draw at all. (Odd tile counts; the 1x1 map is the golden-recorded one.)"""
    env = make_env(map_id, n, mode)
    for seed in (0, 1, 7):
        pos = spawn_only(env, seed)
        expected, rng = legacy_cells(env, seed, mode)
        assert np.array_equal(pos, expected.astype(np.int32)), f"{map_id} {mode} n={n} seed={seed}"
        assert env.np_random.bit_generator.state == rng.bit_generator.state, "the spawn consumed a different amount of randomness"


def _load_legacy_env():
    spec = importlib.util.spec_from_file_location("legacy_env_reference", ROOT / "tests" / "legacy_env_reference.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.MultiAgentExplorationEnv


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("n", (1, 4, 16, 64, 128))
def test_default_map_matches_the_frozen_legacy_env_for_every_seed(mode, n):
    legacy = _load_legacy_env()(num_agents=n, spawn_mode=mode)
    env = make_env("1x1", n, mode)
    assert np.array_equal(env.gt_map, legacy.gt_map)
    for seed in range(20):
        assert np.array_equal(spawn_only(env, seed), spawn_only(legacy, seed)), f"seed {seed}"


# ---------------------------------------------------------------------------------------------------------------------
# state at reset (full reset: lidar reveal, masks, faults)
# ---------------------------------------------------------------------------------------------------------------------
def check_reset_state(env, info):
    pos = env.agent_positions
    check_cells(env, pos, "after reset")
    assert (env.global_map[pos[:, 1], pos[:, 0]] == env.FREE).all(), "the start cell must be known as free after the first sweep"
    assert env.get_action_masks().any(axis=1).all(), "every agent needs a valid goal at the start"
    assert (info["agent_status"] == 0).all() and not env.dyn_occupied.any(), "a new episode starts with an intact fleet"
    assert info["coverage"] > 0.0


@pytest.mark.parametrize("mode", MODES)
def test_reset_state_after_a_fault_episode_on_the_legacy_map(mode):
    faults = FaultConfig(enabled=True, schedule=[(0, 0, "shutdown"), (0, 1, "actuator")])
    env = MultiAgentExplorationEnv(num_agents=16, spawn_mode=mode, fault_config=faults)
    _, info = env.reset(seed=1)
    check_reset_state(env, info)
    for _ in range(2):
        env.step([(0, 0)] * 16)
    assert env.agent_status[0] == 2 and env.dyn_occupied.sum() == 2  # the episode did break agents
    _, info = env.reset(seed=2)
    check_reset_state(env, info)  # the broken agents and their overlay cells are gone


def test_reset_works_from_the_extreme_legal_cells(monkeypatch):
    """The four inner corners (next to the outer wall) are the most extreme cells a spawn may pick: the local crop then
    reaches 16 cells past the map edge, and the first sweep and the masks must still be fine."""
    env = MultiAgentExplorationEnv(num_agents=4, map_tiles=(2, 1), obs_mode="local", local_window=33)
    w, h = env.map_width, env.map_height
    corners = np.array([[1, 1], [w - 2, 1], [1, h - 2], [w - 2, h - 2]], dtype=np.int32)
    assert (env.gt_map[corners[:, 1], corners[:, 0]] != OCC).all()

    def corner_spawn():
        env.agent_positions[:] = corners

    monkeypatch.setattr(env, "_spawn_agents", corner_spawn)
    obs, info = env.reset(seed=0)
    check_reset_state(env, info)
    assert np.isfinite(obs).all() and obs.shape == (4, 5, 33, 33)


@pytest.mark.parametrize("mode", MODES)
def test_reset_state_on_a_tiled_map_with_local_observation(mode):
    env = MultiAgentExplorationEnv(num_agents=32, map_tiles=(2, 1), spawn_mode=mode, obs_mode="local", local_window=15)
    _, info = env.reset(seed=4)
    check_reset_state(env, info)
