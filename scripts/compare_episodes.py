"""Multi-axis episode comparison sweep (docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md).

Runs one fixed policy (a checkpoint, or the rule-based ``frontier``/``random`` baselines) over a grid of
(agent count x fault preset x map size) cells, ``--seeds-per-cell`` seeds each, to completion (no training, no
gradient updates), and writes per-episode + per-cell aggregate statistics. Entirely headless: it imports
``episode_runtime`` (not ``visualize_episode``), which never imports matplotlib.

Output layout, under ``--out-dir/--tag`` (default ``results/compare_episodes/<policy>_<timestamp>``):
  grid.json       -- the grid, seed count, policy/checkpoint, execution_mode, git commit hash, start time
  episodes.jsonl  -- one line per (cell, seed): raw per-episode metrics, including ``scaling_term_sums`` (the
                     episode-summed, already team-scaled team total of each ``env.TEAM_SCALING_ELIGIBLE_TERMS``
                     entry -- ``env.py``'s ``track_scaling_terms`` instrumentation, docs/large_scale/
                     SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md section 7). Comparing this across an
                     ``--agent-counts`` sweep is the cross-N invariance check that ``mean(rewards)`` alone cannot do.
  summary.json    -- one entry per cell: mean/std/min/max of the core metrics + underpowered/high_variance flags
  summary.csv     -- summary.json flattened to a table (stdlib csv, no pandas)

    python scripts/compare_episodes.py --checkpoint best --agent-counts 4,16,64 \
        --fault-presets none,shutdown_light,actuator_light --map-tiles 1x1,3x3,5x5 --seeds-per-cell 10

Custom fault/communication conditions (any FaultConfig/CommConfig field, laid over the presets like train.py's
--fault-json/--comm-json) replace --fault-presets with --conditions:

    python scripts/compare_episodes.py --checkpoint model/<name>/last_masked_ippo_frontier.pth --agent-counts 16 \
        --map-tiles 5x5 --seeds-per-cell 20 --seed-base 20000 --conditions '{"none": {},
        "actuator": {"fault_json": {"actuator_rate": 0.002}}, "wear": {"fault_json": {"wear_enabled": true}},
        "meshlos": {"comm_preset": "mesh", "comm_json": {"require_los": true}}}'

The fault axis of every cell is set explicitly, so a checkpoint trained with a --fault-json is evaluated in a "none"
cell without its training faults. Communication stays the checkpoint's own unless a condition sets comm_preset.

Inline JSON like the example above does not survive PowerShell 5.1 (it strips the inner double quotes) -- on
Windows/PowerShell, put the object in a .json file and pass its path to --conditions instead (see docs/QUICKSTART.md
section 3.5).
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import torch  # noqa: E402

from env import TEAM_SCALING_ELIGIBLE_TERMS  # noqa: E402
from episode_runtime import (  # noqa: E402
    build_trained_model,
    load_checkpoint,
    make_env_from_cfg,
    path_after,
    resolve_checkpoint,
    select_actions,
)
from sim2d import presets as _presets  # noqa: E402
from sim2d.faults import FaultInjector  # noqa: E402
from sim2d.maps import tiled_shape  # noqa: E402
from train import PPOConfig, _env_configs  # noqa: E402

UNDERPOWERED_THRESHOLD = 5.0      # cell-wide expected fault events below this are flagged (fault_preset != "none" only)
                                   # -- for a rate-based condition that also turns on collision_breakdown or
                                   # wear_enabled, the larger of the expected and observed totals decides, since the
                                   # rate formula alone cannot represent collision/wear-driven events (see
                                   # expected_fault_events / aggregate_cell)
HIGH_VARIANCE_CV = 0.15           # coverage's coefficient of variation (std/mean) above this is flagged
CONDITION_NAME_RE = re.compile(r"^[A-Za-z0-9_.+-]+$")  # --conditions keys become cell-key tokens (agents=N,fault=<name>,map=WxH)


# --------------------------------------------------------------------------------------------------------------- grid
def _parse_int_list(text: str, name: str) -> List[int]:
    try:
        values = [int(x) for x in text.split(",") if x.strip()]
    except ValueError:
        raise ValueError(f"{name} must be a comma-separated list of integers, got {text!r}") from None
    if not values:
        raise ValueError(f"{name} must name at least one value, got {text!r}")
    for v in values:
        if v < 1:
            raise ValueError(f"{name} entries must be positive, got {v}")
    return values


def _parse_map_tiles(text: str) -> List[Tuple[int, int]]:
    tiles = []
    for token in text.split(","):
        token = token.strip()
        if not token:
            continue
        try:
            tx, ty = token.lower().split("x")
            tx, ty = int(tx), int(ty)
        except ValueError:
            raise ValueError(f"map_tiles entries must look like '5x5', got {token!r}") from None
        if tx < 1 or ty < 1:
            raise ValueError(f"map_tiles entries must be positive, got {token!r}")
        tiles.append((tx, ty))
    if not tiles:
        raise ValueError(f"--map-tiles must name at least one tile grid, got {text!r}")
    return tiles


def _parse_fault_presets(text: str) -> List[str]:
    names = [x.strip() for x in text.split(",") if x.strip()]
    if not names:
        raise ValueError(f"--fault-presets must name at least one preset, got {text!r}")
    unknown = sorted(set(names) - set(_presets.FAULT_PRESET_NAMES))
    if unknown:
        raise ValueError(f"unknown fault preset(s) {unknown}; available: {list(_presets.FAULT_PRESET_NAMES)}")
    return names


@dataclass
class Condition:
    """One named fault/communication condition for ``--conditions``. ``fault_json``/``comm_json`` are JSON strings laid
    over the presets exactly as train.py's ``--fault-json``/``--comm-json`` do; ``comm_preset=None`` keeps the
    checkpoint's own communication setting."""
    name: str
    fault_preset: str = "none"
    fault_json: Optional[str] = None
    comm_preset: Optional[str] = None
    comm_json: Optional[str] = None


def _no_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    """``object_pairs_hook`` for ``json.loads``: a JSON object with a repeated key silently keeps only the last value
    by default, which would silently drop a whole condition -- reject it instead, at every nesting level."""
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"--conditions: duplicate key {key!r}")
        result[key] = value
    return result


def _parse_conditions(text: str) -> List[Condition]:
    """``--conditions``: a JSON object (inline, or the path of a .json file) mapping a condition name to
    ``{"fault_preset": ..., "fault_json": {...}, "comm_preset": ..., "comm_json": {...}}`` (every key optional).

    Inline JSON is recognised by a leading ``{`` (after stripping leading whitespace); anything else is treated as a
    file path, resolved against the current directory and then the repo root, and read as ``utf-8-sig`` so a BOM left
    by PowerShell 5.1's ``Set-Content -Encoding utf8`` does not break the parse. Inline JSON itself does not survive
    PowerShell 5.1 (it strips the inner quotes), so a ``.json`` file should be used there -- see --help and
    docs/QUICKSTART.md section 3.5."""
    if text.lstrip().startswith("{"):
        raw = json.loads(text, object_pairs_hook=_no_duplicate_keys)
    else:
        path = Path(text)
        if not path.is_file():
            path = ROOT / text
        if not path.is_file():
            raise FileNotFoundError(f"--conditions file not found: {text}")
        raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_no_duplicate_keys)
    if not isinstance(raw, dict) or not raw:
        raise ValueError("--conditions must be a non-empty JSON object {name: {fault_preset, fault_json, comm_preset, comm_json}}")
    allowed = {"fault_preset", "fault_json", "comm_preset", "comm_json"}
    conditions = []
    for name, spec in raw.items():
        if not CONDITION_NAME_RE.match(name):
            raise ValueError(f"--conditions condition name must be non-empty and match {CONDITION_NAME_RE.pattern!r} "
                              f"(it becomes part of the cell key), got {name!r}")
        if not isinstance(spec, dict) or set(spec) - allowed:
            raise ValueError(f"--conditions[{name!r}] must be an object with keys from {sorted(allowed)}, got {spec!r}")
        fault_preset = spec.get("fault_preset", "none")
        if fault_preset not in _presets.FAULT_PRESET_NAMES:
            raise ValueError(f"--conditions[{name!r}]: unknown fault preset {fault_preset!r}")
        comm_preset = spec.get("comm_preset")
        if comm_preset is not None and comm_preset not in _presets.COMM_PRESET_NAMES:
            raise ValueError(f"--conditions[{name!r}]: unknown comm preset {comm_preset!r}")
        if spec.get("comm_json") is not None and comm_preset is None:
            raise ValueError(f"--conditions[{name!r}]: comm_json needs comm_preset set explicitly (e.g. \"mesh\") -- "
                              "otherwise it is applied to whichever comm preset the checkpoint happens to carry, "
                              "silently, which is never what you want")
        dumps = lambda v: None if v is None else json.dumps(v)  # noqa: E731
        condition = Condition(name, fault_preset, dumps(spec.get("fault_json")), comm_preset, dumps(spec.get("comm_json")))
        _resolve_fault_comm(PPOConfig(), condition)  # rejects unknown fields / invalid values up front
        conditions.append(condition)
    return conditions


def _resolve_fault_comm(base_cfg: PPOConfig, condition: Condition):
    """``(fault_config | None, comm_config)`` of ``base_cfg`` under ``condition``, built by train.py's own builder."""
    fields = {"fault_preset": condition.fault_preset, "fault_json": condition.fault_json}
    if condition.comm_preset is not None:
        fields.update(comm_preset=condition.comm_preset, comm_json=condition.comm_json)
    _, fault, comm = _env_configs(PPOConfig(**{**vars(base_cfg), **fields}), warn=False)
    return fault, comm


@dataclass
class GridCell:
    agent_count: int
    fault_preset: str
    map_tiles: Tuple[int, int]
    # set by --conditions; with the defaults a cell is the plain --fault-presets cell
    name: Optional[str] = None
    fault_json: Optional[str] = None
    comm_preset: Optional[str] = None
    comm_json: Optional[str] = None

    @property
    def key(self) -> str:
        w, h = tiled_shape(self.map_tiles)[1], tiled_shape(self.map_tiles)[0]
        return f"agents={self.agent_count},fault={self.name or self.fault_preset},map={w}x{h}"

    @property
    def condition(self) -> Condition:
        return Condition(self.name or self.fault_preset, self.fault_preset, self.fault_json, self.comm_preset, self.comm_json)


def build_grid(agent_counts: List[int], fault_presets: List[str], map_tiles: List[Tuple[int, int]],
               conditions: Optional[List[Condition]] = None) -> List[GridCell]:
    """The (agent count x fault axis x map size) cross product. The fault axis is ``conditions`` when given, otherwise
    the plain ``fault_presets``."""
    if conditions:
        return [GridCell(a, c.fault_preset, m, c.name, c.fault_json, c.comm_preset, c.comm_json)
                for a in agent_counts for c in conditions for m in map_tiles]
    return [GridCell(a, f, m) for a in agent_counts for f in fault_presets for m in map_tiles]


def expected_fault_events_nominal(agent_count: int, max_episode_steps: int, fault_preset: str) -> float:
    """``agent_count * max_episode_steps * (shutdown_rate + actuator_rate)`` -- a nominal approximation, not the
    exact expectation (ignores caps, protect_last_active and early termination; see the design doc section 0)."""
    cfg = _presets.fault_preset(fault_preset)
    if cfg is None:
        return 0.0
    return agent_count * max_episode_steps * (cfg.shutdown_rate + cfg.actuator_rate)


def fault_rate_per_agent_step(fault) -> float:
    """``shutdown_rate + actuator_rate`` of a resolved FaultConfig (0 without faults; the flat baseline before
    hazard_growth scaling -- see :func:`expected_fault_events`)."""
    if fault is None or not fault.enabled:
        return 0.0
    return float(fault.shutdown_rate + fault.actuator_rate)


def _hazard_growth_factor(step_index: int, max_episode_steps: int, hazard_growth: float) -> float:
    """The exact per-step multiplier ``sim2d.faults.FaultInjector.step_random`` applies at ``step_index`` (0-based,
    the step about to run -- ``env.py``'s ``step_index = self.step_count`` taken before incrementing it): ``1 +
    hazard_growth * min(1, step_index / max_episode_steps)``, including its ``hazard_growth <= 0`` / falsy
    ``max_episode_steps`` fallback of no scaling at all."""
    if hazard_growth <= 0.0 or max_episode_steps <= 0:
        return 1.0
    return 1.0 + hazard_growth * min(1.0, max(0.0, step_index / float(max_episode_steps)))


def expected_fault_events(agent_count: int, steps: int, max_episode_steps: int, fault) -> float:
    """Nominal expected count of random shutdown/actuator faults over an episode that ran ``steps`` steps: the flat
    ``fault_rate_per_agent_step`` summed over the exact per-step ``hazard_growth`` multiplier of each step actually
    taken (:func:`_hazard_growth_factor`), instead of the flat ``steps * rate`` this replaced -- which, for AH/ACH/
    AWH/ACWH, undercounted by the mean growth factor (up to 2.5x at hazard_growth=3 over a full-length episode).
    Still a nominal approximation like the flat rate it scales (ignores caps, protect_last_active, state eligibility,
    early termination -- see the design doc section 0); ``fault`` may be ``None`` or disabled, giving 0."""
    rate = fault_rate_per_agent_step(fault)
    if rate <= 0.0:
        return 0.0
    growth_sum = sum(_hazard_growth_factor(i, max_episode_steps, float(fault.hazard_growth)) for i in range(steps))
    return agent_count * rate * growth_sum


# --------------------------------------------------------------------------------------------------------- one episode
def run_episode(
    cell: GridCell, seed: int, policy: str, checkpoint_raw: Any, checkpoint_meta: Dict[str, object],
    base_cfg: PPOConfig, device: torch.device, execution_mode: str,
) -> Dict[str, Any]:
    height, width = tiled_shape(cell.map_tiles)
    # the fault axis is set explicitly (fault_json included), so a checkpoint trained with a fault_json is evaluated in
    # a "none" cell without its training faults; communication stays the checkpoint's unless the condition sets it
    overrides = {"num_agents": cell.agent_count, "map_tiles_x": cell.map_tiles[0], "map_tiles_y": cell.map_tiles[1],
                 "map_width": width, "map_height": height, "fault_preset": cell.fault_preset,
                 "fault_json": cell.fault_json, "execution_mode": execution_mode, "seed": seed}
    if cell.comm_preset is not None:
        overrides.update(comm_preset=cell.comm_preset, comm_json=cell.comm_json)
    cfg = PPOConfig(**{**vars(base_cfg), **overrides})
    fault_config, _ = _resolve_fault_comm(cfg, cell.condition)
    env = make_env_from_cfg(cfg)
    env.track_scaling_terms = True  # cheap (a few float64[N] arrays/step); lets us verify cross-N team-sum
    # invariance of the scaling-eligible terms directly (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md
    # section 7) instead of mean(rewards), which cannot distinguish a flat team total from one scaling with N.
    model = build_trained_model(env, cfg, checkpoint_raw, device) if policy == "trained" else None
    obs, info = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    n = env.num_agents

    status_counts = np.zeros((n, 3), dtype=np.int64)
    travel_cells = np.zeros(n, dtype=np.int64)
    reconstruction_failed = np.zeros(n, dtype=bool)
    fault_events: List[Dict[str, Any]] = []
    collision_counts = {"wall": 0, "agent": 0, "dynamic": 0}
    episode_reward = 0.0
    collisions_total = 0
    steps = 0
    invalid_goals_total = 0
    scaling_term_sums = {term: 0.0 for term in TEAM_SCALING_ELIGIBLE_TERMS}
    comm_components: List[float] = []
    comm_largest: List[float] = []

    while True:
        action_flat = select_actions(policy, env, obs, info, rng, model, device, stochastic=False)
        start_positions = [(int(p[0]), int(p[1])) for p in env.agent_positions]
        obs, rewards, terminated, truncated, info = env.step(action_flat)
        steps += 1
        # counted after step(), not before: this is the status each decision actually left the fleet in, so a robot
        # shut down by its own last decision is credited that decision instead of never being counted as such
        status_counts[np.arange(n), np.asarray(info["agent_status"])] += 1
        episode_reward += float(np.mean(rewards))
        invalid_goals_total += int(info.get("invalid_goals", 0))
        collisions_total += int(info.get("collisions", 0))
        for k in collision_counts:
            collision_counts[k] += int(info.get("collision_counts", {}).get(k, 0))
        for term, value in info.get("scaling_term_sums", {}).items():
            scaling_term_sums[term] += float(value)
        for ev in info.get("fault_events", []):
            fault_events.append({"step": ev["step"], "agent_id": ev["agent_id"], "kind": str(ev["kind"]), "cause": ev["cause"]})
        comm = info.get("comm")
        if comm:
            comm_components.append(float(comm["num_components"]))
            comm_largest.append(float(comm["largest_fraction"]))
        end_positions = [(int(p[0]), int(p[1])) for p in env.agent_positions]
        for a in range(n):
            start, end = start_positions[a], end_positions[a]
            if start == end:
                continue
            sub_path = path_after(env, start, end)
            travel_cells[a] += len(sub_path)
            manhattan = abs(end[0] - start[0]) + abs(end[1] - start[1])
            if len(sub_path) == 1 and manhattan > 1:
                reconstruction_failed[a] = True  # path_after fell back to [end]; not a genuine 1-cell move
        if terminated or truncated:
            break

    fleet_lost = bool(info.get("fleet_lost", False))
    outcome = "success" if terminated else ("fleet_lost" if fleet_lost else "truncated_horizon")
    status_fraction = (status_counts / max(steps, 1)).tolist()

    rate = fault_rate_per_agent_step(fault_config)
    return {
        # rate-based underpowered checks alone cannot see collision/wear-driven events (no shutdown_rate/
        # actuator_rate), so aggregate_cell also needs to know whether they are on for this cell
        "fault_collision_breakdown": bool(fault_config is not None and fault_config.collision_breakdown),
        "fault_wear_enabled": bool(fault_config is not None and fault_config.wear_enabled),
        "cell": cell.key,
        "agent_count": cell.agent_count,
        "condition": cell.name or cell.fault_preset,
        "fault_preset": cell.fault_preset,
        "fault_json": cell.fault_json,
        "comm_preset": cfg.comm_preset,
        "comm_json": cfg.comm_json,
        "faults_enabled": bool(fault_config is not None and fault_config.enabled),
        "fault_rate_per_agent_step": rate,
        "comm_components_mean": float(np.mean(comm_components)) if comm_components else None,
        "comm_largest_fraction_mean": float(np.mean(comm_largest)) if comm_largest else None,
        "map_tiles": f"{cell.map_tiles[0]}x{cell.map_tiles[1]}",
        "seed": seed,
        "policy": policy,
        "checkpoint": str(checkpoint_meta.get("_path", "")) or None,
        "steps": steps,
        "episode_reward": episode_reward,
        "final_coverage": float(info.get("coverage", 0.0)),
        "final_explored_free": int(info.get("explored_free", 0)),
        "total_invalid_goals": invalid_goals_total,
        "total_collisions": collisions_total,
        "collision_counts": collision_counts,
        "outcome": outcome,
        "strict_moves": bool(env.strict_moves),
        "agent_travel_cells_approx": travel_cells.tolist(),
        "path_after_reconstruction_failed": reconstruction_failed.tolist(),
        "agent_status_fraction": status_fraction,
        # this episode's steps x agent_count x (shutdown_rate + actuator_rate) x this episode's exact per-step
        # hazard_growth multipliers (expected_fault_events): the old N x steps x rate overstated it several-fold
        # when episodes end early (64 robots: ~18 of 120) and undercounted it for hazard_growth conditions
        # (AH/ACH/AWH/ACWH), which it ignored entirely
        "expected_fault_events_nominal": expected_fault_events(cell.agent_count, steps, cfg.max_episode_steps, fault_config),
        "observed_fault_events": fault_events,
        "scaling_term_sums": scaling_term_sums,
        # episodes terminate as soon as coverage hits target_coverage, and that happens in far fewer steps at higher
        # agent counts -- comparing raw per-episode totals across --agent-counts confounds the scaling-invariance
        # question with this episode-length effect. Dividing by steps controls for it (section 7 interpretation note).
        "scaling_term_sums_per_step": {term: value / max(steps, 1) for term, value in scaling_term_sums.items()},
    }


# ---------------------------------------------------------------------------------------------------------- aggregate
def _stats(values: List[float]) -> Dict[str, float]:
    return {
        "mean": statistics.fmean(values), "std": statistics.pstdev(values) if len(values) > 1 else 0.0,
        "min": min(values), "max": max(values),
    }


def aggregate_cell(cell_key: str, episodes: List[Dict[str, Any]], seeds_per_cell: int) -> Dict[str, Any]:
    coverage = [e["final_coverage"] for e in episodes]
    entry: Dict[str, Any] = {
        "cell": cell_key,
        "n_episodes": len(episodes),
        "coverage": _stats(coverage),
        "episode_reward": _stats([e["episode_reward"] for e in episodes]),
        "steps": _stats([float(e["steps"]) for e in episodes]),
        "invalid_goals": _stats([float(e["total_invalid_goals"]) for e in episodes]),
        "collisions": _stats([float(e["total_collisions"]) for e in episodes]),
        "travel_cells_avg": _stats([float(np.mean(e["agent_travel_cells_approx"])) for e in episodes]),
        "outcomes": {o: sum(1 for e in episodes if e["outcome"] == o) for o in ("success", "truncated_horizon", "fleet_lost")},
        "scaling_term_sums": {
            term: _stats([float(e["scaling_term_sums"][term]) for e in episodes]) for term in TEAM_SCALING_ELIGIBLE_TERMS
        },
        "scaling_term_sums_per_step": {
            term: _stats([float(e["scaling_term_sums_per_step"][term]) for e in episodes])
            for term in TEAM_SCALING_ELIGIBLE_TERMS
        },
    }
    fault_preset = episodes[0]["fault_preset"]
    expected_total = statistics.fmean(e["expected_fault_events_nominal"] for e in episodes) * seeds_per_cell
    observed_total = sum(len(e.get("observed_fault_events", ())) for e in episodes)
    entry["expected_fault_events_total_nominal"] = expected_total
    entry["observed_fault_events_total"] = observed_total
    for key in ("comm_components_mean", "comm_largest_fraction_mean"):
        values = [e[key] for e in episodes if e.get(key) is not None]
        if values:
            entry[key] = statistics.fmean(values)
    rate = episodes[0].get("fault_rate_per_agent_step")
    if rate is None:
        # records without the resolved config (older episodes.jsonl): the original preset-name rule. "collision" has no
        # shutdown_rate/actuator_rate, so the rate formula is always 0 for it and it is exempt like "none".
        entry["underpowered"] = fault_preset not in ("none", "collision") and expected_total < UNDERPOWERED_THRESHOLD
    elif not episodes[0].get("faults_enabled", False):
        entry["underpowered"] = False
    elif rate > 0.0:
        if episodes[0].get("fault_collision_breakdown") or episodes[0].get("fault_wear_enabled"):
            # a rate plus collision_breakdown/wear_enabled: the rate formula alone ignores the collision/wear-driven
            # events on top of it, so an underpowered rate call is overruled by what was actually observed
            entry["underpowered"] = max(expected_total, observed_total) < UNDERPOWERED_THRESHOLD
        else:
            entry["underpowered"] = expected_total < UNDERPOWERED_THRESHOLD
    else:
        # collision breakdown / wear / schedule only: the rate formula cannot represent them, count what happened
        entry["underpowered"] = observed_total < UNDERPOWERED_THRESHOLD
    cov_mean = entry["coverage"]["mean"]
    cv = (entry["coverage"]["std"] / cov_mean) if cov_mean > 0 else 0.0
    entry["high_variance"] = cv > HIGH_VARIANCE_CV
    return entry


def write_summary_csv(summary: List[Dict[str, Any]], path: Path) -> None:
    if not summary:
        return
    rows = []
    for entry in summary:
        row = {"cell": entry["cell"], "n_episodes": entry["n_episodes"], "underpowered": entry["underpowered"],
               "high_variance": entry["high_variance"],
               "expected_fault_events_total_nominal": entry.get("expected_fault_events_total_nominal"),
               "observed_fault_events_total": entry.get("observed_fault_events_total"),
               "comm_components_mean": entry.get("comm_components_mean"),
               "comm_largest_fraction_mean": entry.get("comm_largest_fraction_mean")}
        for metric in ("coverage", "episode_reward", "steps", "invalid_goals", "collisions", "travel_cells_avg"):
            for stat, value in entry[metric].items():
                row[f"{metric}_{stat}"] = value
        for outcome, count in entry["outcomes"].items():
            row[f"outcome_{outcome}"] = count
        for term, term_stats in entry["scaling_term_sums"].items():
            for stat, value in term_stats.items():
                row[f"scaling_{term}_{stat}"] = value
        for term, term_stats in entry["scaling_term_sums_per_step"].items():
            for stat, value in term_stats.items():
                row[f"scaling_{term}_per_step_{stat}"] = value
        rows.append(row)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def validate_grid(grid: List[GridCell], base_cfg: PPOConfig) -> None:
    """Build the fault config of every distinct (agent_count, condition) pair in ``grid`` -- the same way
    :func:`run_episode` will -- and construct a :class:`FaultInjector` from it, before any episode runs. Some checks
    (e.g. a ``schedule`` agent index against the fleet size) depend on ``agent_count`` and only happen when
    ``FaultInjector`` is built, not at ``--conditions`` parse time, which uses a placeholder ``PPOConfig()``; without
    this, a long sweep could die partway through a cell, after earlier cells already wrote output but before
    ``summary.json``/``summary.csv`` existed at all."""
    checked = set()
    for cell in grid:
        key = (cell.agent_count, cell.name or cell.fault_preset)
        if key in checked:
            continue
        checked.add(key)
        overrides = {"num_agents": cell.agent_count, "fault_preset": cell.fault_preset, "fault_json": cell.fault_json}
        if cell.comm_preset is not None:
            overrides.update(comm_preset=cell.comm_preset, comm_json=cell.comm_json)
        cfg = PPOConfig(**{**vars(base_cfg), **overrides})
        fault_config, _ = _resolve_fault_comm(cfg, cell.condition)
        if fault_config is not None:
            FaultInjector(fault_config, cell.agent_count, np.random.default_rng(0))


# --------------------------------------------------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--policy", choices=["trained", "frontier", "random"], default="trained")
    parser.add_argument("--checkpoint", default="best", help="'best'/'last' or an explicit path (policy=trained only)")
    parser.add_argument("--agent-counts", default="4,16,64")
    parser.add_argument("--fault-presets", default="none,shutdown_light,actuator_light")
    parser.add_argument("--conditions", default=None,
                        help='named fault/comm conditions replacing --fault-presets: a JSON object (inline, if it '
                             'starts with "{", or otherwise the path of a .json file) {"name": {"fault_preset": ..., '
                             '"fault_json": {...}, "comm_preset": ..., "comm_json": {...}}}; every key optional '
                             '(fault_preset defaults to "none", comm to the checkpoint\'s own -- comm_json needs '
                             "comm_preset set explicitly). Inline JSON does not survive PowerShell 5.1 (it strips "
                             "the inner quotes) -- use a .json file there instead")
    parser.add_argument("--map-tiles", default="1x1,3x3,5x5")
    parser.add_argument("--seeds-per-cell", type=int, default=10)
    parser.add_argument("--seed-base", type=int, default=0)
    parser.add_argument("--execution-mode", choices=["grid", "kinematic"], default="grid")
    parser.add_argument("--tag", default=None)
    parser.add_argument("--out-dir", default="results/compare_episodes")
    parser.add_argument("--render-worst-n", type=int, default=0,
                         help="after the sweep, re-render the K worst episodes by --render-metric via visualize_episode.py")
    parser.add_argument("--render-metric", default="final_coverage", help="episodes.jsonl field to rank worst-first for --render-worst-n")
    parser.add_argument("--no-cuda", action="store_true")
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    args = build_parser().parse_args(argv)
    if args.seeds_per_cell < 1:
        raise ValueError(f"--seeds-per-cell must be a positive integer, got {args.seeds_per_cell}")
    agent_counts = _parse_int_list(args.agent_counts, "--agent-counts")
    fault_presets = _parse_fault_presets(args.fault_presets)
    conditions = _parse_conditions(args.conditions) if args.conditions else None
    map_tiles = _parse_map_tiles(args.map_tiles)
    grid = build_grid(agent_counts, fault_presets, map_tiles, conditions)
    keys = [cell.key for cell in grid]
    if len(set(keys)) != len(keys):
        duplicates = sorted({k for k in keys if keys.count(k) > 1})
        raise ValueError(f"grid cells are not unique, would silently merge in summary.json: {duplicates}")

    device = torch.device("cuda" if (not args.no_cuda and torch.cuda.is_available()) else "cpu")
    checkpoint_raw: Any = None
    checkpoint_meta: Dict[str, object] = {}
    resolved_checkpoint: Optional[Path] = None
    base_cfg = PPOConfig()
    if args.policy == "trained":
        resolved_checkpoint = resolve_checkpoint(args.checkpoint)
        checkpoint_raw, checkpoint_meta, base_cfg = load_checkpoint(resolved_checkpoint, device)
        checkpoint_meta["_path"] = str(resolved_checkpoint)
        if base_cfg.obs_mode == "map" and any(t != (base_cfg.map_tiles_x, base_cfg.map_tiles_y) for t in map_tiles):
            print(f"warning: checkpoint trained obs_mode='map' at map_tiles={base_cfg.map_tiles_x}x"
                  f"{base_cfg.map_tiles_y}; evaluating it at a different map size loads and runs, but "
                  "generalization to that map size has not been separately verified (see "
                  "docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md section 0).", file=sys.stderr)

    validate_grid(grid, base_cfg)  # every (agent_count, condition) pair, before any episode runs or output exists

    tag = args.tag or f"{args.policy}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    out_dir = Path(args.out_dir) / tag
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        commit = None
    grid_meta = {
        "policy": args.policy, "checkpoint": str(resolved_checkpoint) if resolved_checkpoint else None,
        "agent_counts": agent_counts, "fault_presets": None if conditions else fault_presets,
        "conditions": [vars(c) for c in conditions] if conditions else None,
        "map_tiles": [f"{tx}x{ty}" for tx, ty in map_tiles], "seeds_per_cell": args.seeds_per_cell,
        "seed_base": args.seed_base, "execution_mode": args.execution_mode, "n_cells": len(grid),
        "git_commit": commit, "started_at": datetime.now().isoformat(),
    }
    (out_dir / "grid.json").write_text(json.dumps(grid_meta, indent=2), encoding="utf-8")

    episodes_path = out_dir / "episodes.jsonl"
    by_cell: Dict[str, List[Dict[str, Any]]] = {}
    with episodes_path.open("w", encoding="utf-8") as f:
        for cell in grid:
            for i in range(args.seeds_per_cell):
                seed = args.seed_base + i
                episode = run_episode(cell, seed, args.policy, checkpoint_raw, checkpoint_meta, base_cfg, device,
                                       args.execution_mode)
                f.write(json.dumps(episode) + "\n")
                by_cell.setdefault(cell.key, []).append(episode)
            print(f"done: {cell.key} ({args.seeds_per_cell} seeds)")

    summary = [aggregate_cell(key, eps, args.seeds_per_cell) for key, eps in by_cell.items()]
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    write_summary_csv(summary, out_dir / "summary.csv")

    for entry in summary:
        flags = " ".join(f for f, on in (("UNDERPOWERED", entry["underpowered"]), ("HIGH_VARIANCE", entry["high_variance"])) if on)
        print(f"{entry['cell']}: coverage={entry['coverage']['mean']:.3f}±{entry['coverage']['std']:.3f} "
              f"steps={entry['steps']['mean']:.1f} {flags}")

    if args.render_worst_n > 0:
        all_episodes = [e for eps in by_cell.values() for e in eps]
        worst = sorted(all_episodes, key=lambda e: e.get(args.render_metric, 0.0))[: args.render_worst_n]
        print(f"--render-worst-n {args.render_worst_n}: re-rendering via visualize_episode.py is not wired up for "
              "non-default agent counts/fault presets/map sizes yet (visualize_episode.py has no such CLI overrides "
              "-- see docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md section 3.5/6 item 11). Worst episodes:")
        for e in worst:
            print(f"  {e['cell']} seed={e['seed']} {args.render_metric}={e.get(args.render_metric)}")

    print(f"Outputs written to: {out_dir}")


if __name__ == "__main__":
    main()
