"""Throughput benchmark of ``MultiAgentExplorationEnv`` (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 5).

Protocol: for every (backend, observation mode, agent count) build the environment, ``reset``, run ``--warmup`` untimed
steps (they also load the Numba kernels from the cache) and then time ``--steps`` calls of ``env.step`` with random valid
actions. The actions come from ``info["action_mask"]`` and a private generator, so the environment's own random stream is
untouched and a run is reproducible from ``--seed``. The action sampling is not part of the timed region.

Reported per configuration: milliseconds per step (mean / median / min / max), env steps per second, agent steps per second
(env steps per second x agents), coverage at the start and at the end of the timed window, and the time per pipeline stage
taken from the optional stage timer of the environment (``env.profile``, off unless this script switches it on). Stages
are exclusive and add up to the step time up to a small remainder; a stage ``a/b`` is a part of ``a`` (e.g. ``masks/ig``).

The map observation costs ``N * 5 * H * W * 4`` bytes per step, so it is only run up to ``--map-mode-max-agents`` (64)
agents; larger counts are skipped with the reason and the memory estimate printed. Numbers depend on how far the episode
has progressed (the known map grows, so the frontier and path work changes): use ``--warmup`` to move the timed window
into the episode, and read the coverage columns.

``--legacy-compare`` additionally times the default configuration (``--legacy-agents`` = 4 agents, 50x30, map observation,
grid backend) of the current environment against the frozen legacy environment of ``tests/legacy_env_reference.py`` with
the same protocol, alternating the two ``--legacy-repeats`` times. The two run the same trajectory (the equivalence tests guarantee it), which
the script checks through the final coverage.

The script writes nothing except ``--json PATH`` (Numba's own on-disk kernel cache aside).

    python scripts/bench_env_fps.py --agents 4 16 64 128 --map-tiles 5x5 --obs-modes map local --json out.json
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402  (numpy does not read NUMBA_NUM_THREADS; numba and the env are imported after the parse)

MAP_MODE_MAX_AGENTS = 64
BASE_W, BASE_H = 50, 30  # the default tile; kept here so that the memory estimate needs no environment import

# top-level stages of a step in the order they run, with their table labels; the parts of "masks" (derived state) follow
STAGE_COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("faults", "faults"),
    ("masks", "masks"),
    ("paths", "planning"),
    ("moves", "movement"),
    ("lidar", "lidar"),
    ("reward", "reward"),
    ("info", "info"),
    ("obs", "obs"),
)
MASK_PARTS: Tuple[Tuple[str, str], ...] = (
    ("masks/planning", "planning map"),
    ("masks/ig", "info gain"),
    ("masks/flow", "flow field"),
    ("masks/reach", "reach+masks"),
    ("masks/knn_aux", "knn/aux"),
)


# ---------------------------------------------------------------------------------------------------------------------
# helpers (no numba / environment import, so a test can import this module cheaply)
# ---------------------------------------------------------------------------------------------------------------------

def parse_tiles(text: str) -> Tuple[int, int]:
    """``"5x5"`` -> ``(5, 5)`` (tiles in x, tiles in y)."""
    try:
        tx, ty = (int(v) for v in text.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"map tiles must look like 5x5, got {text!r}") from None
    if tx < 1 or ty < 1:
        raise argparse.ArgumentTypeError(f"map tiles must be positive, got {text!r}")
    return tx, ty


def map_mode_memory(num_agents: int, tiles: Tuple[int, int]) -> Dict[str, int]:
    """Bytes of the per-step arrays that scale with ``N * H * W`` in map observation mode."""
    h, w = BASE_H * tiles[1], BASE_W * tiles[0]
    return {
        "observation": num_agents * 5 * h * w * 4,
        "action_mask": num_agents * h * w,
        "visit_counts": num_agents * h * w * 2,
    }


def sample_actions(mask: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """One uniformly random valid flat action per row of ``mask`` (``bool[N, A]``) -> ``int64[N]``."""
    out = np.empty(mask.shape[0], dtype=np.int64)
    for i in range(mask.shape[0]):
        valid = np.flatnonzero(mask[i])
        out[i] = valid[rng.integers(valid.size)] if valid.size else 0
    return out


def summarize_times(times: Sequence[float]) -> Dict[str, float]:
    ms = np.asarray(times, dtype=np.float64) * 1e3
    mean_ms = float(ms.mean())
    return {
        "mean_ms": mean_ms,
        "median_ms": float(np.median(ms)),
        "min_ms": float(ms.min()),
        "max_ms": float(ms.max()),
        "env_steps_per_s": 1e3 / mean_ms,
    }


def run_case(
    make_env: Callable[[], Any], steps: int, warmup: int, seed: int, profile: bool = True
) -> Dict[str, Any]:
    """Time one configuration -> result dict (see the module docstring for the protocol)."""
    t = time.perf_counter()
    env = make_env()
    build_s = time.perf_counter() - t
    t = time.perf_counter()
    _, info = env.reset(seed=seed)
    reset_s = time.perf_counter() - t
    rng = np.random.default_rng(seed + 1)
    n = int(env.num_agents)
    resets = 0

    def advance(info: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        _, _, terminated, truncated, info = env.step(sample_actions(info["action_mask"], rng))
        return info, bool(terminated or truncated)

    for _ in range(warmup):
        info, done = advance(info)
        if done:  # an episode that ends inside the warm-up restarts, the timed window then starts fresh
            _, info = env.reset()
    coverage_start = float(info["coverage"])

    can_profile = profile and hasattr(env, "profile")
    if can_profile:
        env.profile = {}
    gc.collect()
    times: List[float] = []
    for _ in range(steps):
        actions = sample_actions(info["action_mask"], rng)
        t = time.perf_counter()
        _, _, terminated, truncated, info = env.step(actions)
        times.append(time.perf_counter() - t)
        if terminated or truncated:
            resets += 1
            saved = env.profile if can_profile else None
            if can_profile:
                env.profile = None  # the reset is not part of the timed steps
            _, info = env.reset()
            if can_profile:
                env.profile = saved
    coverage_end = float(info["coverage"])

    result: Dict[str, Any] = {"num_agents": n, "steps": steps, "warmup": warmup, "seed": seed, "episode_restarts": resets}
    result.update(summarize_times(times))
    result["agent_steps_per_s"] = result["env_steps_per_s"] * n
    result["build_s"] = build_s
    result["reset_ms"] = reset_s * 1e3
    result["coverage_start"] = coverage_start
    result["coverage_end"] = coverage_end
    if can_profile and env.profile:
        result["stages_ms"] = {k: v * 1e3 / steps for k, v in sorted(env.profile.items())}
        env.profile = None
    return result


def load_legacy_env_class():
    """``MultiAgentExplorationEnv`` of the frozen legacy module, or ``None`` when the file is not there."""
    import importlib.util

    path = ROOT / "tests" / "legacy_env_reference.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("legacy_env_reference_bench", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.MultiAgentExplorationEnv


# ---------------------------------------------------------------------------------------------------------------------
# environment info and printing
# ---------------------------------------------------------------------------------------------------------------------

def _cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    return platform.processor() or platform.machine()


def environment_info(threads_requested: Optional[int]) -> Dict[str, Any]:
    import numba

    info: Dict[str, Any] = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu": _cpu_name(),
        "logical_cpus": os.cpu_count(),
        "numpy": np.__version__,
        "numba": numba.__version__,
        "numba_threads": int(numba.get_num_threads()),
        "numba_threads_requested": threads_requested,
        "numba_num_threads_env": os.environ.get("NUMBA_NUM_THREADS"),
    }
    try:
        import psutil

        info["cpu_percent_before"] = float(psutil.cpu_percent(interval=0.3))
    except Exception:  # noqa: BLE001 - psutil is optional
        pass
    return info


def _fmt_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(headers)]
    lines = ["  ".join(h.rjust(w) for h, w in zip(headers, widths))]
    lines.append("  ".join("-" * w for w in widths))
    lines.extend("  ".join(c.rjust(w) for c, w in zip(r, widths)) for r in rows)
    return "\n".join(lines)


def _mb(nbytes: float) -> str:
    return f"{nbytes / 2**20:.1f} MB"


def print_results(results: List[Dict[str, Any]]) -> None:
    main_rows = []
    for r in results:
        cfg = r["config"]
        head = [cfg["execution_mode"], cfg["obs_mode"], str(cfg["num_agents"]), cfg["map"]]
        if r.get("skipped"):
            main_rows.append(head + ["skipped"] + [""] * 6)
            continue
        if r.get("error"):
            main_rows.append(head + ["error"] + [""] * 6)
            continue
        main_rows.append(
            head
            + [
                f"{r['mean_ms']:.2f}",
                f"{r['median_ms']:.2f}",
                f"{r['max_ms']:.2f}",
                f"{r['env_steps_per_s']:.1f}",
                f"{r['agent_steps_per_s']:.0f}",
                f"{r['coverage_start']:.2f}->{r['coverage_end']:.2f}" + (f" r{r['episode_restarts']}" if r["episode_restarts"] else ""),
                f"{r['reset_ms']:.0f}",
            ]
        )
    print("\nThroughput (random valid actions, mean over the timed steps; rN = the episode restarted N times)")
    print(_fmt_table(
        ["backend", "obs", "agents", "map", "ms/step", "median", "max", "env step/s", "agent step/s", "coverage", "reset ms"],
        main_rows,
    ))

    staged = [r for r in results if "stages_ms" in r]
    if staged:
        rows = []
        for r in staged:
            cfg, st = r["config"], r["stages_ms"]
            top = sum(v for k, v in st.items() if "/" not in k)
            rows.append([cfg["execution_mode"], cfg["obs_mode"], str(cfg["num_agents"]), cfg["map"]]
                        + [f"{st.get(k, 0.0):.2f}" for k, _ in STAGE_COLUMNS] + [f"{r['mean_ms'] - top:.2f}"])
        print("\nStage time per step in ms ('rest' = step time - listed stages)")
        print(_fmt_table(["backend", "obs", "agents", "map"] + [label for _, label in STAGE_COLUMNS] + ["rest"], rows))
        rows = []
        for r in staged:
            cfg, st = r["config"], r["stages_ms"]
            parts = [st.get(k, 0.0) for k, _ in MASK_PARTS]
            rows.append([cfg["execution_mode"], cfg["obs_mode"], str(cfg["num_agents"]), cfg["map"], f"{st.get('masks', 0.0):.2f}"]
                        + [f"{v:.2f}" for v in parts] + [f"{st.get('masks', 0.0) - sum(parts):.2f}"])
        print("\nParts of the masks stage (derived state) in ms per step")
        print(_fmt_table(["backend", "obs", "agents", "map", "masks"] + [label for _, label in MASK_PARTS] + ["other"], rows))

    for r in results:
        if r.get("skipped"):
            print(f"skipped {r['config']['execution_mode']}/{r['config']['obs_mode']}/{r['config']['num_agents']} agents: {r['reason']}")
        if r.get("error"):
            print(f"error in {r['config']}: {r['error']}")


def print_legacy(cmp: Dict[str, Any]) -> None:
    n = cmp["config"]["num_agents"]
    print(f"\nDefault configuration ({n} agents, 50x30, map observation, grid) against the legacy environment")
    rows = [
        [name, f"{cmp[name]['median_ms']:.3f}", f"{cmp[name]['min_ms']:.3f}", f"{cmp[name]['env_steps_per_s']:.1f}"]
        for name in ("legacy", "current") if name in cmp
    ]
    print(_fmt_table(["env", "median ms/step", "best ms/step", "env step/s"], rows))
    if "speedup_median" in cmp:
        print(f"current / legacy speed = {cmp['speedup_median']:.2f}x (median of {cmp['repeats']} alternating runs), "
              f"same trajectory: {cmp['same_trajectory']}")


# ---------------------------------------------------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--agents", type=int, nargs="+", default=[4, 16, 64, 128], help="agent counts (1..128)")
    p.add_argument("--map-tiles", type=parse_tiles, nargs="+", default=[(5, 5)], metavar="TXxTY", help="e.g. 5x5 (246x146)")
    p.add_argument("--obs-modes", nargs="+", choices=("map", "local"), default=["map", "local"])
    p.add_argument("--execution-mode", nargs="+", choices=("grid", "kinematic"), default=["grid"], dest="execution_modes")
    p.add_argument("--steps", type=int, default=30, help="timed steps per configuration")
    p.add_argument("--warmup", type=int, default=3, help="untimed steps before the timed window")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--repeats", type=int, default=1,
                   help="runs of every configuration; the one with the median step time is reported (noisy shared machines)")
    p.add_argument("--threads", type=int, default=None, help="Numba thread count (default: Numba's own default)")
    p.add_argument("--json", type=Path, default=None, metavar="PATH", help="write the results here (the only file written)")
    p.add_argument("--no-profile", action="store_true", help="do not switch the stage timer on")
    p.add_argument("--map-mode-max-agents", type=int, default=MAP_MODE_MAX_AGENTS,
                   help="largest agent count that runs with map observations (default 64)")
    p.add_argument("--legacy-compare", action="store_true",
                   help="also time the default 4-agent 50x30 configuration against the frozen legacy environment")
    p.add_argument("--legacy-repeats", type=int, default=5, help="alternating runs of each environment for --legacy-compare")
    p.add_argument("--legacy-agents", type=int, default=4, help="agent count of the --legacy-compare configuration (1..128)")
    return p


def _config_dict(mode: str, obs: str, n: int, tiles: Tuple[int, int]) -> Dict[str, Any]:
    return {
        "execution_mode": mode,
        "obs_mode": obs,
        "num_agents": n,
        "map_tiles": list(tiles),
        "map": f"{BASE_W * tiles[0]}x{BASE_H * tiles[1]}",
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.steps < 1 or args.warmup < 0 or args.repeats < 1:
        raise SystemExit("--steps and --repeats must be >= 1 and --warmup >= 0")
    for n in [*args.agents, args.legacy_agents]:
        if not 1 <= n <= 128:
            raise SystemExit(f"agent counts must be in 1..128, got {n}")
    if args.threads is not None:
        if args.threads < 1:
            raise SystemExit("--threads must be >= 1")
        os.environ["NUMBA_NUM_THREADS"] = str(args.threads)  # read when numba is imported, below

    import numba

    if args.threads is not None:
        numba.set_num_threads(min(args.threads, numba.config.NUMBA_NUM_THREADS))
    from env import MultiAgentExplorationEnv  # noqa: E402

    env_info = environment_info(args.threads)
    print("Environment")
    for key in ("cpu", "logical_cpus", "platform", "python", "numpy", "numba", "numba_threads", "cpu_percent_before"):
        if key in env_info:
            print(f"  {key}: {env_info[key]}")
    print(f"  protocol: {args.steps} timed steps after {args.warmup} warm-up steps, seed {args.seed}, "
          f"{args.repeats} repeat(s), stage timer {'off' if args.no_profile else 'on'}")

    results: List[Dict[str, Any]] = []
    failed = False
    horizon = args.steps + args.warmup + 10  # no truncation inside the run
    for tiles in args.map_tiles:
        for mode in args.execution_modes:
            for obs in args.obs_modes:
                for n in args.agents:
                    cfg = _config_dict(mode, obs, n, tiles)
                    if obs == "map" and n > args.map_mode_max_agents:
                        mem = map_mode_memory(n, tiles)
                        reason = (
                            f"map observations are limited to {args.map_mode_max_agents} agents "
                            f"(observation {_mb(mem['observation'])} per step, action masks {_mb(mem['action_mask'])}, "
                            f"visit counts {_mb(mem['visit_counts'])})"
                        )
                        results.append({"config": cfg, "skipped": True, "reason": reason, "memory_bytes": mem})
                        print(f"skip {mode}/{obs}/{n} agents/{cfg['map']}: {reason}")
                        continue

                    def make_env(n=n, obs=obs, mode=mode, tiles=tiles):
                        return MultiAgentExplorationEnv(
                            num_agents=n, map_tiles=tiles, obs_mode=obs, execution_mode=mode, max_episode_steps=horizon
                        )

                    print(f"run  {mode}/{obs}/{n} agents/{cfg['map']} ...", flush=True)
                    try:
                        runs = [run_case(make_env, args.steps, args.warmup, args.seed, profile=not args.no_profile)
                                for _ in range(args.repeats)]
                        res = sorted(runs, key=lambda r: r["mean_ms"])[len(runs) // 2]
                        res["repeats_mean_ms"] = [r["mean_ms"] for r in runs]
                    except Exception as exc:  # noqa: BLE001 - keep going, report and fail at the end
                        failed = True
                        results.append({"config": cfg, "error": f"{type(exc).__name__}: {exc}"})
                        continue
                    res["config"] = cfg
                    results.append(res)

    print_results(results)

    legacy: Optional[Dict[str, Any]] = None
    if args.legacy_compare:
        legacy_cls = load_legacy_env_class()
        if legacy_cls is None:
            print("\nlegacy comparison skipped: tests/legacy_env_reference.py not found")
        else:
            legacy = {
                "config": {"num_agents": args.legacy_agents, "map": "50x30", "obs_mode": "map", "execution_mode": "grid"},
                "repeats": args.legacy_repeats,
            }
            runs: Dict[str, List[Dict[str, Any]]] = {"legacy": [], "current": []}
            for rep in range(args.legacy_repeats):
                for name, factory in (
                    ("legacy", lambda: legacy_cls(num_agents=args.legacy_agents, max_episode_steps=horizon)),
                    ("current", lambda: MultiAgentExplorationEnv(num_agents=args.legacy_agents, max_episode_steps=horizon)),
                ):
                    runs[name].append(run_case(factory, args.steps, args.warmup, args.seed, profile=False))
            for name, rs in runs.items():
                legacy[name] = {
                    "median_ms": statistics.median(r["median_ms"] for r in rs),
                    "min_ms": min(r["mean_ms"] for r in rs),
                    "env_steps_per_s": 1e3 / statistics.median(r["mean_ms"] for r in rs),
                    "runs_mean_ms": [r["mean_ms"] for r in rs],
                }
            legacy["speedup_median"] = legacy["legacy"]["median_ms"] / legacy["current"]["median_ms"]
            legacy["same_trajectory"] = all(
                a["coverage_end"] == b["coverage_end"] for a, b in zip(runs["legacy"], runs["current"])
            )
            print_legacy(legacy)

    if args.json is not None:
        payload = {
            "schema": 1,
            "created_unix": time.time(),
            "environment": env_info,
            "numba_threading_layer": _threading_layer(),
            "protocol": {
                "steps": args.steps, "warmup": args.warmup, "seed": args.seed, "repeats": args.repeats, "obs_modes": args.obs_modes,
                "execution_modes": args.execution_modes, "map_mode_max_agents": args.map_mode_max_agents,
                "stage_timer": not args.no_profile,
            },
            "results": results,
            "legacy_compare": legacy,
        }
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nwrote {out}")
    return 1 if failed else 0


def _threading_layer() -> Optional[str]:
    import numba

    try:
        return str(numba.threading_layer())
    except Exception:  # noqa: BLE001 - no parallel kernel ran
        return None


if __name__ == "__main__":
    sys.exit(main())
