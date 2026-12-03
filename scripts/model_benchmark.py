"""Catalogue every trained model and compare them on common benchmarks (used by notebooks/04_benchmark_models.ipynb).

Three things live here so the notebook only holds settings, tables and figures:

- **Catalogue** (:func:`discover_models`): every ``runs/<run>/config.json`` that is a real training run (smoke tests and
  scratch runs are skipped), joined with its archive under ``model/<label>/`` (via ``manifest.json``'s
  ``source_run_dir``) or its protected copy under ``checkpoints/campaign/<run_name>_<hash>/`` (paired by time, the
  same rule ``scripts/run_queue.py`` uses), plus a summary of its own training-time evaluation (``metrics.csv``).
- **Benchmark index** (:func:`load_benchmark_episodes`): every ``results/compare_episodes/<tag>/`` written by
  ``scripts/compare_episodes.py``, mapped back to a catalogued model and checkpoint kind through the checkpoint path in
  ``grid.json``. Conditions are matched by the environment they actually produced for that model (fault settings, and
  the communication the condition set or else the model's own), not by their name, so two result folders that used the
  name "A" for different fault rates never get mixed, and "no override" equals "comm_preset ideal" for a model trained
  with ideal comm but not for one trained with a mesh.
- **Benchmark runner** (:func:`run_benchmark`): runs ``scripts/compare_episodes.py`` for a (model, checkpoint, suite)
  that has no results yet, on the CPU at the lowest process priority so a training queue on the same machine keeps
  its speed.
- **Snapshots** (:func:`render_episode`, :func:`compose_snapshot`): one replay per model with ``visualize_episode.py``
  (same idle-priority CPU rule, written where notebook 02 keeps its replays, ``outputs/<model>/episode[_last]/``) and a
  1x2 picture of its initial and final map in ``outputs/benchmark/snapshots/``.

Storage contract -- every model has ONE name, ``run_naming.name_for_run_dir`` (``<YYYYMMDD>_<HHMMSS>_<WxH>_<N>agents
[_<run name>]``), shared by the three per-model folders, and the notebook reuses what is there before computing anything:

- ``model/<name>/`` -- archived checkpoints, config.json, manifest.json. Read only (never written here).
- ``logs/<name>/`` -- train.log/stdout.log (read). Logs of what this module runs for the model are added as
  ``nb04_*.log`` (replays, benchmark evaluations).
- ``outputs/<name>/`` -- shared with notebook 02. Replays live in ``episode[_<kind>][_seed<N>]/`` (02's layout); this
  module's per-model material lives in ``outputs/<name>/benchmark/``:
  ``model_info.json`` (catalogue entry, training summary and eval series, with a fingerprint of the source files --
  reused while the fingerprint matches), ``snapshot_<kind>_s<seed>.png`` (initial/final 1x2), ``episodes.jsonl`` (this
  model's benchmark episodes, kept in sync with ``results/compare_episodes/``: whatever is in either place is merged,
  and the merged set is written back here), ``card.md`` (the model card draft).
- ``outputs/benchmark/`` -- cross-model tables and figures only.

Only the standard library, numpy and matplotlib are needed (the kernels used here have no pandas).
"""
from __future__ import annotations

import csv
import dataclasses
import json
import os
import re
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = ROOT / "runs"
MODEL_DIR = ROOT / "model"
CAMPAIGN_DIR = ROOT / "checkpoints" / "campaign"
RESULTS_DIR = ROOT / "results" / "compare_episodes"
CKPT_NAMES = {"best": "best_masked_ippo_frontier.pth", "last": "last_masked_ippo_frontier.pth"}
SKIP_RUN_PATTERNS = ("smoke", "_recovery_scratch")
MIN_TRAINING_UPDATES = 50           # shorter runs are smoke tests, not models
HIGH_COLLISIONS = 100               # an episode with at least this many robot-robot collisions counts as "high-collision"
DEADLOCK_COLLISIONS = HIGH_COLLISIONS   # older name, kept for callers; it is a collision-count proxy, not proof of a deadlock
OUTPUTS_DIR = ROOT / "outputs"
LOGS_DIR = ROOT / "logs"
SNAPSHOT_DIR = OUTPUTS_DIR / "benchmark" / "snapshots"   # old location (before per-model folders); kept for migration
INFO_VERSION = 3                                          # bump when model_info.json's content changes


def _run_naming():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import run_naming
    return run_naming


def _atomic_write_text(path: Path, text: str) -> None:
    """Write via a sibling temp file + os.replace, so a reader never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def model_out_dir(key: str) -> Path:
    """outputs/<name>/ -- shared with notebook 02."""
    return OUTPUTS_DIR / key


def bench_dir(key: str) -> Path:
    """outputs/<name>/benchmark/ -- this module's per-model material."""
    return OUTPUTS_DIR / key / "benchmark"


def model_logs_dir(key: str) -> Path:
    """logs/<name>/ -- train.log lives here; nb04_*.log files are added."""
    return LOGS_DIR / key


# ------------------------------------------------------------------------------------------------------- catalogue
@dataclass
class TrainedModel:
    key: str                                  # model/ label when archived, else the runs/ folder name
    run_name: str                             # config.json run_name
    run_dir: Path
    config: Dict[str, Any]
    archive: Optional[Path] = None            # model/<label>/
    protected: Optional[Path] = None          # checkpoints/campaign/<run_name>_<hash>/
    manifest: Dict[str, Any] = field(default_factory=dict)
    checkpoints: Dict[str, Path] = field(default_factory=dict)   # kind -> file
    training: Dict[str, Any] = field(default_factory=dict)       # summary_from_metrics()
    status: str = ""                                              # "done" | "training" | "stopped"
    series: Dict[str, List[float]] = field(default_factory=dict)  # training-time eval: update/coverage/steps/collisions
    cache: str = ""                                               # model_info.json: "reused" | "written"

    @property
    def num_agents(self) -> int:
        return int(self.config.get("num_agents") or 0)

    @property
    def group(self) -> str:
        """Comparable scale: robots, map tiles and observation mode (a 1x1 'map' obs model cannot run on a 5x5 map)."""
        return f"{self.num_agents}agents_{self.config.get('map_tiles_x')}x{self.config.get('map_tiles_y')}_{self.config.get('obs_mode')}"

    @property
    def condition(self) -> str:
        return condition_tag(self.run_name)

    @property
    def seed(self) -> Optional[int]:
        return self.config.get("seed")

    @property
    def started_at(self) -> str:
        m = re.search(r"(\d{8})_(\d{6})$", self.run_dir.name)
        return f"{m.group(1)}_{m.group(2)}" if m else ""

    @property
    def short(self) -> str:
        """A short display name: '<N>a <condition> s<seed>' (figure legends)."""
        return f"{self.num_agents}a {self.condition} s{self.seed}"


def condition_tag(run_name: str) -> str:
    """'large16_actuatorhazard_seed7_2000upd' -> 'actuatorhazard', 'C0b_seed13' -> 'C0b', 'masked_ippo_frontier' -> 'base'."""
    name = re.sub(r"^large\d+_", "", run_name)
    name = re.sub(r"_seed\d+.*$", "", name)
    return "base" if name in ("masked_ippo_frontier", "") else name


def describe_condition(cfg: Dict[str, Any]) -> str:
    """Human-readable training condition: reward preset (+json), fault preset (+json), comm preset (+json)."""
    def one(axis: str, preset: Any, extra: Any) -> str:
        # a JSON on top of preset "none" is the whole setting ("fault=none {...}" would read as "no faults")
        if extra and preset in (None, "none"):
            return f"{axis}={extra}"
        return f"{axis}={preset}" + (f" + {extra}" if extra else "")
    return " | ".join([one("reward", cfg.get("reward_preset"), cfg.get("reward_json")),
                       one("fault", cfg.get("fault_preset"), cfg.get("fault_json")),
                       one("comm", cfg.get("comm_preset"), cfg.get("comm_json"))])


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _archives_by_run_dir() -> Dict[str, Tuple[Path, Dict[str, Any]]]:
    out = {}
    if MODEL_DIR.is_dir():
        for d in MODEL_DIR.iterdir():
            man = _read_json(d / "manifest.json")
            src = man.get("source_run_dir")
            if src:
                out[Path(src).name] = (d, man)
    return out


def _protected_for(run_name: str, run_dir: Path, next_start: float = float("inf")) -> Optional[Path]:
    """The protected copy of this run: a checkpoints/campaign/<run_name>_<hash>/ folder holding both checkpoints whose
    checkpoints were written while this run was the latest of its name -- after its config.json and before the next run
    of the same name started (``next_start``). copy2 keeps train.py's write times, so a copy made from a later run of
    the same name falls outside the window. If several qualify, the earliest one is taken (the first protection made
    after this run); ``protected.json``'s ``train_started_at``, when present, must also fall in the window."""
    if not CAMPAIGN_DIR.is_dir():
        return None
    started = (run_dir / "config.json").stat().st_mtime if (run_dir / "config.json").exists() else 0.0
    pattern = re.compile(rf"^{re.escape(run_name)}_[0-9a-f]{{6,}}$")
    best = None
    for d in CAMPAIGN_DIR.iterdir():
        files = [d / n for n in CKPT_NAMES.values()]
        if not (d.is_dir() and pattern.match(d.name) and all(f.exists() for f in files)):
            continue
        oldest = min(f.stat().st_mtime for f in files)
        marker_start = _read_json(d / "protected.json").get("train_started_at")
        if isinstance(marker_start, (int, float)) and not started - 60.0 <= marker_start < next_start:
            continue
        if started <= oldest < next_start and (best is None or oldest < best[1]):
            best = (d, oldest)
    return best[0] if best else None


def summary_from_metrics(run_dir: Path, target: float = 0.95) -> Dict[str, Any]:
    """Training-time evaluation summary from metrics.csv (each run evaluated under its OWN training condition)."""
    path = run_dir / "metrics.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    ev = [r for r in rows if r.get("mode") == "eval"]
    tr = [r for r in rows if r.get("mode") != "eval"]

    def col(rs, k):
        vals = []
        for r in rs:
            v = r.get(k)
            if v not in (None, ""):
                try:
                    fv = float(v)
                    if fv == fv:
                        vals.append(fv)
                except ValueError:
                    pass
        return vals

    if not ev:
        return {"train_updates": len(tr)}

    last5 = ev[-5:]
    cov = col(ev, "coverage")
    best_i = max(range(len(ev)), key=lambda i: cov[i])
    first_hit = next((int(r["update"]) for r in ev if float(r["coverage"]) >= target), None)
    out: Dict[str, Any] = {
        "train_updates": int(tr[-1]["update"]) if tr else 0,
        "eval_points": len(ev),
        "last5_coverage": statistics.fmean(col(last5, "coverage")),
        "last5_steps": statistics.fmean(col(last5, "steps")),
        "last5_collisions": statistics.fmean(col(last5, "collisions")),
        "best_coverage": cov[best_i],
        "best_coverage_update": int(ev[best_i]["update"]),
        "first_update_at_target": first_hit,
        "final_coverage": cov[-1],
        "final_steps": float(ev[-1]["steps"]),
    }
    ev_rew = col(last5, "reward")
    if ev_rew:
        out["last5_eval_reward"] = statistics.fmean(ev_rew)
    all_ev_rew = col(ev, "reward")
    if all_ev_rew:
        out["best_eval_reward"] = max(all_ev_rew)
    if tr:
        last10 = tr[-10:]
        for key, out_key in (
            ("reward", "last10_train_reward"),
            ("coverage", "last10_train_coverage"),
            ("entropy", "last10_entropy"),
            ("value_loss", "last10_value_loss"),
            ("policy_loss", "last10_policy_loss"),
            ("approx_kl", "last10_approx_kl"),
            ("clip_frac", "last10_clip_frac"),
            ("invalid_goals", "last10_invalid_goals"),
            ("collisions", "last10_train_collisions"),
        ):
            vals = col(last10, key)
            if vals:
                out[out_key] = statistics.fmean(vals)
    # wall time: config.json is written at start, metrics.csv last at the end
    try:
        out["wall_hours"] = (path.stat().st_mtime - (run_dir / "config.json").stat().st_mtime) / 3600.0
    except OSError:
        pass
    fm = run_dir / "fault_metrics.jsonl"
    if fm.exists():
        recs = [json.loads(line) for line in fm.read_text(encoding="utf-8").splitlines() if line.strip()]
        trn = [r for r in recs if r.get("mode") == "train"]
        if trn:
            out["train_faults_per_update"] = statistics.fmean(sum(r.get("fault_events", {}).values()) for r in trn)
            out["train_active_frac"] = statistics.fmean(r.get("active_frac", 1.0) for r in trn)
    return out


def eval_series(run_dir: Path) -> Dict[str, List[float]]:
    """Training-time evaluation points from metrics.csv: update, coverage, steps, collisions, reward."""
    path = run_dir / "metrics.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        ev = [r for r in csv.DictReader(f) if r.get("mode") == "eval"]
    out: Dict[str, List[float]] = {
        "update": [int(r["update"]) for r in ev],
        "coverage": [float(r["coverage"]) for r in ev],
        "steps": [float(r["steps"]) for r in ev],
        "collisions": [float(r["collisions"]) for r in ev],
    }
    if ev and all(r.get("reward") not in (None, "") for r in ev):
        out["reward"] = [float(r["reward"]) for r in ev]
    return out


def train_series(run_dir: Path) -> Dict[str, List[float]]:
    """Training-mode update curves from metrics.csv (reward, coverage, entropy, value_loss, policy_loss, approx_kl, etc.)."""
    path = run_dir / "metrics.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        tr = [r for r in csv.DictReader(f) if r.get("mode") == "train"]
    if not tr:
        return {}
    keys = ("reward", "coverage", "collisions", "invalid_goals", "policy_loss", "value_loss", "entropy", "approx_kl", "clip_frac")
    out: Dict[str, List[float]] = {"update": [int(float(r["update"])) for r in tr if r.get("update") not in (None, "")]}
    for k in keys:
        vals = []
        for r in tr:
            v = r.get(k)
            try:
                vals.append(float(v) if v not in (None, "") else float("nan"))
            except ValueError:
                vals.append(float("nan"))
        out[k] = vals
    return out


def _fingerprint(paths: Iterable[Path]) -> List[List[Any]]:
    """[name, size, mtime] of each existing file -- changes whenever a source file changes."""
    out = []
    for path in paths:
        if path.exists():
            st = path.stat()
            out.append([str(path.relative_to(ROOT)).replace("\\", "/"), st.st_size, st.st_mtime_ns])
    return out


def _info_sources(m: "TrainedModel") -> List[Path]:
    src = [m.run_dir / "metrics.csv", m.run_dir / "config.json", m.run_dir / "fault_metrics.jsonl"]
    if m.archive:
        src.append(m.archive / "manifest.json")
    if m.protected:
        src.append(m.protected / CKPT_NAMES["last"])
    return src + list(m.checkpoints.values())


def _info_payload(m: "TrainedModel") -> Dict[str, Any]:
    return {"version": INFO_VERSION, "key": m.key, "run_dir": str(m.run_dir.relative_to(ROOT)).replace("\\", "/"),
            "run_name": m.run_name, "group": m.group, "condition": m.condition, "seed": m.seed,
            "archive": str(m.archive.relative_to(ROOT)).replace("\\", "/") if m.archive else None,
            "protected": str(m.protected.relative_to(ROOT)).replace("\\", "/") if m.protected else None,
            "checkpoints": {k: str(v.relative_to(ROOT)).replace("\\", "/") for k, v in m.checkpoints.items()},
            "status": m.status, "training": m.training, "series": m.series,
            "fingerprint": _fingerprint(_info_sources(m)), "written_at": time.strftime("%Y-%m-%dT%H:%M:%S")}


def _run_status(run_dir: Path, cfg: Dict[str, Any], training: Dict[str, Any], fresh_s: float = 1800.0) -> str:
    """'done' when metrics.csv reached total_updates, 'training' when it is short but was written in the last
    ``fresh_s`` seconds, otherwise 'stopped' (crashed or interrupted)."""
    if int(training.get("train_updates") or 0) >= int(cfg.get("total_updates") or 0):
        return "done"
    metrics = run_dir / "metrics.csv"
    recent = metrics.exists() and time.time() - metrics.stat().st_mtime < fresh_s
    return "training" if recent else "stopped"


def discover_models(include_without_checkpoint: bool = True, use_cache: bool = True, write_cache: bool = True) -> List[TrainedModel]:
    """Every real training run under runs/, with its archive / protected checkpoints and training summary.

    The training summary and eval series are read from ``outputs/<name>/benchmark/model_info.json`` when its
    fingerprint (metrics.csv, config.json, fault_metrics.jsonl, manifest and checkpoint files) still matches and the run
    is finished; otherwise they are computed from runs/ and written there (``use_cache=False`` forces recomputation)."""
    archives = _archives_by_run_dir()
    models: List[TrainedModel] = []
    # start times of every run, per run name, so a protected copy is paired with the run that produced it
    starts: Dict[str, List[float]] = {}
    for cfg_path in RUNS_DIR.glob("*/config.json"):
        name = str(_read_json(cfg_path).get("run_name") or cfg_path.parent.name)
        starts.setdefault(name, []).append(cfg_path.stat().st_mtime)
    for cfg_path in sorted(RUNS_DIR.glob("*/config.json")):
        run_dir = cfg_path.parent
        if any(p in run_dir.name for p in SKIP_RUN_PATTERNS):
            continue
        cfg = _read_json(cfg_path)
        if int(cfg.get("total_updates") or 0) < MIN_TRAINING_UPDATES or not cfg.get("obs_mode"):
            continue
        run_name = str(cfg.get("run_name") or run_dir.name)
        try:
            shared = _run_naming().name_for_run_dir(run_dir)   # the one name logs/, model/ and outputs/ share
        except ValueError:
            shared = run_dir.name
        m = TrainedModel(key=shared, run_name=run_name, run_dir=run_dir, config=cfg)
        if run_dir.name in archives:
            m.archive, m.manifest = archives[run_dir.name]   # model/<folder>; the key stays the shared name even if the
            # folder was named differently, so logs/ and outputs/ never split from it
            m.checkpoints = {k: m.archive / n for k, n in CKPT_NAMES.items() if (m.archive / n).exists()}
        else:
            here = cfg_path.stat().st_mtime
            later = [s for s in starts.get(run_name, []) if s > here]
            m.protected = _protected_for(run_name, run_dir, next_start=min(later, default=float("inf")))
            if m.protected is not None:
                m.checkpoints = {k: m.protected / n for k, n in CKPT_NAMES.items()}
        if not m.checkpoints and not include_without_checkpoint:
            continue
        info_path = bench_dir(m.key) / "model_info.json"
        cached = _read_json(info_path) if use_cache else {}
        if (cached.get("version") == INFO_VERSION and cached.get("fingerprint") == _fingerprint(_info_sources(m))
                and cached.get("status") in ("done", "stopped")):   # a run still training is always re-read
            m.training, m.series, m.status, m.cache = cached.get("training", {}), cached.get("series", {}), cached["status"], "reused"
        else:
            m.training = summary_from_metrics(run_dir)
            m.series = eval_series(run_dir)
            m.status = _run_status(run_dir, cfg, m.training)
            if write_cache:
                _atomic_write_text(info_path, json.dumps(_info_payload(m), indent=2, ensure_ascii=False))
                m.cache = "written"
        models.append(m)
    models.sort(key=lambda m: (m.num_agents, m.group, m.started_at))
    return models


def catalogue_rows(models: Sequence[TrainedModel]) -> List[Dict[str, Any]]:
    rows = []
    for m in models:
        t = m.training
        rows.append({
            "key": m.key, "group": m.group, "condition": m.condition, "seed": m.seed,
            "updates": (m.config.get("total_updates") if m.status == "done"
                        else f"{t.get('train_updates', 0)}/{m.config.get('total_updates')}"),
            "status": m.status, "started": m.started_at,
            "checkpoints": "+".join(sorted(m.checkpoints)) or "-",
            "where": "model/" if m.archive else ("campaign/" if m.protected else "-"),
            "last5_cov": t.get("last5_coverage"), "last5_steps": t.get("last5_steps"),
            "last5_coll": t.get("last5_collisions"), "first_0.95": t.get("first_update_at_target"),
            "wall_h": t.get("wall_hours"),
        })
    return rows


def _condition_bullets(cfg: Dict[str, Any]) -> List[str]:
    def one(preset: Any, extra: Any) -> str:
        if extra and preset in (None, "none"):
            return f"`{extra}`"
        return f"`{preset}`" + (f" + `{extra}`" if extra else "")
    return [f"  - 보상: {one(cfg.get('reward_preset'), cfg.get('reward_json'))}",
            f"  - 고장: {one(cfg.get('fault_preset'), cfg.get('fault_json'))}",
            f"  - 통신: {one(cfg.get('comm_preset'), cfg.get('comm_json'))}"]


def model_visual_lines(m: TrainedModel, kind: str = "last", seed: int = 7, image_base: Optional[str] = None) -> List[str]:
    """Markdown for one model's figures in reading order: (1) initial/final snapshot, (2) training progress pairs,
    (3) PPO diagnostic pairs, (4) episode pair + every agents_<kind>/ image on its own line. Missing files are skipped.
    image_base None: paths relative to notebooks/; "" : relative to outputs/<key>/benchmark/ (card.md)."""
    if image_base is None:
        base = f"../assets/figure/04_benchmark_models/{m.key}/benchmark/"
        abase = f"../assets/figure/04_benchmark_models/{m.key}/agents_{kind}/"
        mbase = "../assets/movie/04_benchmark_models/"
    else:
        base, abase, mbase = image_base, f"../agents_{kind}/", f"../../../assets/movie/04_benchmark_models/"
    out: List[str] = []

    def add(caption: str, alt: str, rel: str, path: Path) -> None:
        if path.exists():
            out.extend([caption, "", f"![{alt}]({rel})", ""]) if caption else out.extend([f"![{alt}]({rel})", ""])

    if kind in m.checkpoints:
        sp = snapshot_path(m, kind, seed)
        add(f"- 그림 1. 시뮬레이션(학습 조건, `{kind}`, 시드 {seed}): 왼쪽 초기화, 오른쪽 종료", f"{m.short} 초기화 / 종료", base + sp.name, sp)
        gif_name = f"{m.key}_{kind}_seed{seed}.gif"
        gif_path = ROOT / "assets" / "movie" / "04_benchmark_models" / gif_name
        add(f"- 대표 에피소드 재생 영상(학습 조건, `{kind}`, 시드 {seed}):", f"{m.short} 재생 영상", mbase + gif_name, gif_path)
    first = True
    for name in ("progress_a", "progress_b"):
        p = pair_path(m, name)
        add("- 그림 2. 학습·평가 진행: Train/Eval Coverage, Eval Steps, Train Invalid Goals & Collisions" if first and p.exists() else "",
            f"{m.short} {name}", base + p.name, p)
        first = first and not p.exists()
    first = True
    for name in ("ppo_a", "ppo_b", "ppo_c"):
        p = pair_path(m, name)
        add("- 그림 3. PPO 진단: Train Return·Policy Entropy, Value Loss·Approx KL, Policy Loss·Eval Return" if first and p.exists() else "",
            f"{m.short} {name}", base + p.name, p)
        first = first and not p.exists()
    if kind in m.checkpoints:
        ep = episode_pair_path(m, kind, seed)
        add(f"- 그림 4. 대표 에피소드(`{kind}`, 시드 {seed}): Episode Coverage Curve, Episode Reward Curve, 이어서 에이전트 분석을 한 장씩",
            f"{m.short} 에피소드 커브", base + ep.name, ep)
        adir = agents_dir(m, kind, seed)
        for fn in AGENT_SINGLE_PNGS:
            add("", f"{m.short} {fn[:-4]}", abase + fn, adir / fn)
    return out


# ----------------------------------------------------------------------------------------------- training weights
PPO_WEIGHT_KEYS = ("lr", "gamma", "gae_lambda", "clip_coef", "value_clip_coef", "value_loss_coef", "entropy_coef_start",
                   "entropy_coef_end", "max_grad_norm", "target_kl", "ppo_epochs", "rollout_steps", "minibatch_size",
                   "hidden_dim", "total_updates")
REWARD_CARD_TERMS = ("success_bonus", "step_penalty", "invalid_goal_penalty", "no_progress_penalty", "collision_wall_penalty",
                     "collision_agent_penalty", "free_cell_reward", "frontier_utility_coef", "progress_coef",
                     "individual_discovery_coef", "social_margin_bonus", "path_length_coef", "team_delta_free_coef")
WEIGHTS_VERSION = 1


def effective_reward_weights(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """The reward coefficients a run really trained with: reward_preset laid over by reward_json (the way train.py builds
    them). A config without a preset (the first runs) is the legacy reward. {} if the simulator cannot be imported."""
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from sim2d import presets as _presets
        rc = _presets.reward_preset(cfg.get("reward_preset") or "legacy")
        extra = cfg.get("reward_json")
        if isinstance(extra, str) and extra.strip():
            extra = json.loads(extra)
        if extra:
            rc = _presets.apply_overrides(rc, extra)
        out = dataclasses.asdict(rc)
        out["team_scaling_terms"] = list(out.get("team_scaling_terms", ()))
        return out
    except Exception:
        return {}


def _checkpoint_weight_stats(path: Path) -> Dict[str, Any]:
    """Parameter count and L2 norms of a checkpoint's state_dict, in total and per top-level module (encoder, heads, ...)."""
    import torch
    ck = torch.load(str(path), map_location="cpu", weights_only=False)
    sd = ck["model_state_dict"]
    mods: Dict[str, Dict[str, float]] = {}
    total_sq, total_n = 0.0, 0
    for k, v in sd.items():
        t = v.detach().float()
        top = k.split(".")[0]
        d = mods.setdefault(top, {"params": 0, "sq": 0.0})
        d["params"] += int(t.numel())
        d["sq"] += float((t ** 2).sum())
        total_n += int(t.numel())
        total_sq += float((t ** 2).sum())
    return {"params": total_n, "l2": total_sq ** 0.5,
            "modules": {k: {"params": d["params"], "l2": d["sq"] ** 0.5} for k, d in mods.items()},
            "eval_stats": ck.get("eval_stats") or {}}


def _checkpoint_distance(a: Path, b: Path) -> Optional[float]:
    """||theta_b - theta_a|| / ||theta_a|| over all parameters (how far `last` moved from `best`)."""
    import torch
    sa = torch.load(str(a), map_location="cpu", weights_only=False)["model_state_dict"]
    sb = torch.load(str(b), map_location="cpu", weights_only=False)["model_state_dict"]
    num = den = 0.0
    for k, va in sa.items():
        if k not in sb or sb[k].shape != va.shape:
            return None
        num += float(((sb[k].float() - va.float()) ** 2).sum())
        den += float((va.float() ** 2).sum())
    return (num ** 0.5) / max(den ** 0.5, 1e-12)


def weights_summary(m: TrainedModel, regenerate: bool = False) -> Dict[str, Any]:
    """Per-run record of the main weights, cached in outputs/<key>/benchmark/weights.json (rebuilt when config or
    checkpoints change): PPO hyper-parameters, effective reward coefficients, and checkpoint weight statistics."""
    path = bench_dir(m.key) / "weights.json"
    fp = _fingerprint(list(m.checkpoints.values()) + [m.run_dir / "config.json"])
    cached = _read_json(path) if path.exists() else {}
    if not regenerate and cached.get("version") == WEIGHTS_VERSION and cached.get("fingerprint") == fp:
        return cached
    cfg = m.config
    out: Dict[str, Any] = {
        "version": WEIGHTS_VERSION, "fingerprint": fp, "key": m.key,
        "ppo": {k: cfg.get(k) for k in PPO_WEIGHT_KEYS},
        "reward_preset": cfg.get("reward_preset") or "legacy", "reward_json": cfg.get("reward_json"),
        "reward": effective_reward_weights(cfg),
        "network": {},
    }
    try:
        for kind, ck in m.checkpoints.items():
            out["network"][kind] = _checkpoint_weight_stats(ck)
        if "best" in m.checkpoints and "last" in m.checkpoints:
            out["last_vs_best_rel_dist"] = _checkpoint_distance(m.checkpoints["best"], m.checkpoints["last"])
    except Exception as exc:   # torch missing or a checkpoint that cannot be read: keep the config part
        out["network_error"] = repr(exc)
    _atomic_write_text(path, json.dumps(out, indent=2, ensure_ascii=False))
    return out


def _g(v: Any) -> str:
    return "-" if v is None else (f"{v:g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v))


PPO_LABELS = (("lr", "학습률 lr"), ("gamma", "할인율 γ"), ("gae_lambda", "GAE λ"), ("clip_coef", "정책 clip"),
              ("value_clip_coef", "value clip"), ("value_loss_coef", "value 손실 계수"), ("entropy_coef_start", "엔트로피 계수 시작"),
              ("entropy_coef_end", "엔트로피 계수 끝"), ("max_grad_norm", "max grad norm"), ("target_kl", "target KL"),
              ("ppo_epochs", "PPO epoch"), ("rollout_steps", "rollout 길이"), ("minibatch_size", "minibatch"),
              ("hidden_dim", "hidden 차원"), ("total_updates", "총 update"))
REWARD_LABELS = (("success_bonus", "성공 보너스"), ("step_penalty", "스텝 페널티"), ("invalid_goal_penalty", "잘못된 목표"),
                 ("no_progress_penalty", "진행 없음"), ("collision_wall_penalty", "벽 충돌"), ("collision_agent_penalty", "로봇 간 충돌"),
                 ("free_cell_reward", "빈 칸 발견"), ("frontier_utility_coef", "프런티어 효용"), ("progress_coef", "경로 진행"),
                 ("individual_discovery_coef", "개별 발견 몫"), ("social_margin_bonus", "사회적 거리 보너스"),
                 ("path_length_coef", "경로 길이"), ("team_delta_free_coef", "팀 발견 몫"), ("team_scaling_mode", "팀 스케일링"),
                 ("team_scaling_terms", "스케일링 대상 항"), ("wall_hit_abort", "벽 충돌 시 경로 중단"))


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return out


def _pair_rows(items: Sequence[Tuple[str, str]]) -> List[List[str]]:
    """[(label, value)...] laid out as 4 columns (label, value, label, value) so a long list stays short."""
    half = (len(items) + 1) // 2
    left, right = items[:half], items[half:]
    return [[l[0], l[1], *(right[i] if i < len(right) else ("", ""))] for i, l in enumerate(left)]


def _rw_cell(rw: Dict[str, Any], k: str) -> str:
    """One reward value as table text; the scaling target list only means something when a scaling mode is on."""
    if k == "team_scaling_terms" and rw.get("team_scaling_mode", "none") == "none":
        return "-"
    return _fmt_w(k, rw.get(k))


def _fmt_w(k: str, v: Any) -> str:
    if isinstance(v, list):
        return ", ".join(v) if v else "-"
    if isinstance(v, bool):
        return "예" if v else "아니오"
    return _g(v)


def weights_card_lines(m: TrainedModel, kind: str = "last") -> List[str]:
    """Card section 'training weights' as three small tables: PPO hyper-parameters, effective reward coefficients, checkpoint norms."""
    w = weights_summary(m)
    lines = ["- 학습 가중치:", ""]
    p = w.get("ppo", {})
    lines += _md_table(["PPO 항목", "값", "PPO 항목", "값"], _pair_rows([(lab, _g(p.get(k))) for k, lab in PPO_LABELS]))
    rw = w.get("reward", {})
    if rw:
        extra = " + `reward_json`" if w.get("reward_json") else ""
        lines += ["", f"보상 계수 (`{w.get('reward_preset')}`{extra} 적용 후):", ""]
        lines += _md_table(["보상 항목", "값", "보상 항목", "값"], _pair_rows([(lab, _rw_cell(rw, k)) for k, lab in REWARD_LABELS]))
    net = w.get("network", {})
    if net:
        mods = list(next(iter(net.values()))["modules"])
        hdr = ["체크포인트", "파라미터 수", "전체 L2 노름"] + [f"{k} L2" for k in mods] + ["`best`→`last` 이동량"]
        rows = []
        for kd in ("best", "last"):
            if kd in net:
                n = net[kd]
                dist = w.get("last_vs_best_rel_dist")
                rows.append([f"`{kd}`", f"{n['params']:,}", f"{n['l2']:.2f}"] + [f"{n['modules'][k]['l2']:.2f}" for k in mods]
                            + [f"{dist:.1%}" if kd == "last" and dist is not None else "-"])
        lines += ["", "체크포인트 가중치 통계:", ""] + _md_table(hdr, rows)
    lines.append("")
    return lines


def _model_labels(models: Sequence[TrainedModel]) -> Dict[str, str]:
    from collections import Counter
    c = Counter((m.group, m.short) for m in models)
    return {m.key: (m.short if c[(m.group, m.short)] == 1 else f"{m.short} ({m.key[:13]})") for m in models}


def weights_overview_markdown(models: Sequence[TrainedModel]) -> Dict[str, str]:
    """Cross-model tables of the training weights, one markdown table per topic, rows grouped by scale group:
    'ppo' (shared settings + only the columns that differ), 'reward' (only the varying columns; values that differ from the
    column's most common value are bold), 'network' (parameters, L2 norms, best->last distance)."""
    from collections import Counter
    groups = sorted({m.group for m in models}, key=lambda g: (int(g.split("agents")[0]), g))
    ordered = [m for g in groups for m in models if m.group == g]
    labels = _model_labels(ordered)
    W = {m.key: weights_summary(m) for m in ordered}
    out: Dict[str, str] = {}

    # --- PPO
    keys = [k for k, _ in PPO_LABELS]
    vary = [k for k in keys if len({str(W[m.key]["ppo"].get(k)) for m in ordered}) > 1]
    common = [(lab, _g(W[ordered[0].key]["ppo"].get(k))) for k, lab in PPO_LABELS if k not in vary]
    txt = ["공통 PPO 설정(모든 모델이 같다):", ""] + _md_table(["PPO 항목", "값", "PPO 항목", "값"], _pair_rows(common))
    if vary:
        lab = dict(PPO_LABELS)
        buckets: Dict[Tuple[str, Tuple[str, ...]], List[str]] = {}
        for g in groups:
            for m in [x for x in ordered if x.group == g]:
                buckets.setdefault((g, tuple(_g(W[m.key]["ppo"].get(k)) for k in vary)), []).append(labels[m.key])
        rows = [[g, *vals, ", ".join(names)] for (g, vals), names in buckets.items()]
        txt += ["", "모델마다 다른 PPO 설정(값이 같은 모델은 한 줄로 묶었다):", ""] + _md_table(["그룹"] + [lab[k] for k in vary] + ["해당 모델"], rows)
    out["ppo"] = "\n".join(txt)

    # --- reward
    rkeys = [k for k, _ in REWARD_LABELS]
    def rv(m, k):
        v = W[m.key].get("reward", {}).get(k)
        return ",".join(v) if isinstance(v, list) else v
    rvary = [k for k in rkeys if len({str(rv(m, k)) for m in ordered}) > 1]
    rlab = dict(REWARD_LABELS)
    mode = {k: Counter(str(rv(m, k)) for m in ordered).most_common(1)[0][0] for k in rvary}
    buckets_r: Dict[Tuple[str, Tuple[str, ...]], List[str]] = {}
    for g in groups:
        for m in [x for x in ordered if x.group == g]:
            rw_ = W[m.key].get("reward", {})
            cells = []
            for k in rvary:
                s_ = _rw_cell(rw_, k)
                cells.append(s_ if str(rv(m, k)) == mode[k] or s_ == "-" else f"**{s_}**")
            buckets_r.setdefault((g, (W[m.key].get("reward_preset", "-"), *cells)), []).append(labels[m.key])
    rows = [[g, vals[0], *vals[1:], ", ".join(names)] for (g, vals), names in buckets_r.items()]
    common_r = [(rlab[k], _rw_cell(W[ordered[0].key].get("reward", {}), k)) for k in rkeys if k not in rvary]
    txt = ["공통 보상 계수(모든 모델이 같다):", ""] + _md_table(["보상 항목", "값", "보상 항목", "값"], _pair_rows(common_r))
    txt += ["", "모델마다 다른 보상 계수(값이 같은 모델은 한 줄로 묶었다, 굵은 값 = 그 열에서 가장 흔한 값과 다름):", ""]
    txt += _md_table(["그룹", "프리셋"] + [rlab[k] for k in rvary] + ["해당 모델"], rows)
    out["reward"] = "\n".join(txt)

    # --- checkpoint weights
    rows = []
    for g in groups:
        for i, m in enumerate([x for x in ordered if x.group == g]):
            net = W[m.key].get("network", {})
            if "last" not in net:
                rows.append([g if i == 0 else "", labels[m.key], "-", "-", "-", "-", "-"])
                continue
            n = net["last"]
            mods = ", ".join(f"{k} {v['l2']:.1f}" for k, v in n["modules"].items())
            dist = W[m.key].get("last_vs_best_rel_dist")
            rows.append([g if i == 0 else "", labels[m.key], f"{n['params']:,}", f"{n['l2']:.2f}", mods,
                         f"{net['best']['l2']:.2f}" if "best" in net else "-", f"{dist:.1%}" if dist is not None else "-"])
    out["network"] = "\n".join(_md_table(["그룹", "모델", "파라미터 수", "`last` 전체 L2", "`last` 모듈별 L2", "`best` 전체 L2", "`best`→`last` 이동량"], rows))
    return out


def export_weights_csv(models: Sequence[TrainedModel], path: Path, regenerate: bool = False) -> List[Dict[str, Any]]:
    """outputs/benchmark/model_weights.csv: one row per run -- PPO hyper-parameters, every effective reward coefficient and
    the best/last checkpoint weight statistics (parameter count, L2 norms, last-vs-best distance)."""
    rows: List[Dict[str, Any]] = []
    for m in models:
        w = weights_summary(m, regenerate=regenerate)
        row: Dict[str, Any] = {"key": m.key, "short": m.short, "group": m.group, "status": m.status, "seed": m.seed,
                               "reward_preset": w.get("reward_preset"), "reward_json": json.dumps(w.get("reward_json"), ensure_ascii=False)
                               if w.get("reward_json") else ""}
        row.update({f"ppo_{k}": v for k, v in w.get("ppo", {}).items()})
        for k, v in w.get("reward", {}).items():
            row[f"reward_{k}"] = ",".join(v) if isinstance(v, list) else v
        for kind in ("best", "last"):
            n = w.get("network", {}).get(kind)
            row[f"{kind}_params"] = n["params"] if n else ""
            row[f"{kind}_l2"] = round(n["l2"], 4) if n else ""
            for mod, d in (n["modules"].items() if n else []):
                row[f"{kind}_l2_{mod}"] = round(d["l2"], 4)
        dist = w.get("last_vs_best_rel_dist")
        row["last_vs_best_rel_dist"] = round(dist, 5) if dist is not None else ""
        rows.append(row)
    keys: List[str] = []
    for r in rows:
        keys += [k for k in r if k not in keys]
    rows = [{k: r.get(k, "") for k in keys} for r in rows]
    write_csv(rows, path)
    return rows


def model_card_markdown(m: TrainedModel, snapshot_kind: str = "last", snapshot_seed: int = 7, notes: Sequence[str] = (),
                        image_base: Optional[str] = None) -> str:
    """A markdown card for the notebook's model register: '####' heading, facts as bullets, the 1x2 snapshot image
    plus multi-row training/episode/agent panels (paths relative to notebooks/), and memo bullets."""
    t, c = m.training, m.config
    ckpt = ", ".join(f"`{k}`" for k in sorted(m.checkpoints)) or "없음(체크포인트가 남지 않음)"
    where = (f"`model/{m.archive.name}/`" if m.archive else
             f"`checkpoints/campaign/{m.protected.name}/`" if m.protected else "보관 안 됨")
    started = m.started_at
    started_txt = f"{started[:4]}-{started[4:6]}-{started[6:8]} {started[9:11]}:{started[11:13]}" if len(started) == 15 else started
    lines = [
        f"#### {m.short} — `{m.key}`",
        "",
        f"- 모델 키: `{m.key}`",
        f"- run 폴더: `{m.run_dir.name}` (run 이름 `{m.run_name}`)",
        f"- 학습 시작: {started_txt}, 커밋 {m.manifest.get('git_commit', '-')}",
        f"- 규모: {m.num_agents}대, 지도 {c.get('map_width')}x{c.get('map_height')}({c.get('map_tiles_x')}x{c.get('map_tiles_y')} 타일), "
        f"관측 `{c.get('obs_mode')}`" + (f"/`{c.get('neighbor_obs')}`" if c.get("neighbor_obs") else ""),
        "- 학습 조건:",
        *_condition_bullets(c),
        f"- 학습량: 시드 {m.seed}, {c.get('total_updates')} update" + (f", 약 {t['wall_hours']:.1f}시간" if t.get("wall_hours") else "")
        + {"done": "", "training": " (학습 중)", "stopped": " (중간에 멈춤)"}.get(m.status, ""),
        f"- 보관: {where}, 체크포인트 {ckpt}",
    ]
    if t.get("eval_points"):
        hit = t.get("first_update_at_target")
        lines += [
            "- 학습 중 평가(자기 학습 조건):",
            f"  - 마지막 5개 평균: 커버리지 {t['last5_coverage']:.3f}, {t['last5_steps']:.1f}스텝, 충돌 {t['last5_collisions']:.1f}",
            f"  - 최고 커버리지: {t['best_coverage']:.3f} (update {t['best_coverage_update']})",
            f"  - 0.95 첫 도달: " + (f"update {hit}" if hit is not None else "없음"),
        ]
    if t.get("last10_entropy") is not None:
        lines.append(
            f"- 학습 말미 PPO 진단(마지막 10 update 평균): 엔트로피 {t['last10_entropy']:.3f}, "
            f"가치 손실 {t.get('last10_value_loss', float('nan')):.2f}, 정책 손실 {t.get('last10_policy_loss', float('nan')):.4f}, "
            f"KL {t.get('last10_approx_kl', float('nan')):.4f}"
        )
    if t.get("train_faults_per_update") is not None:
        lines.append(f"- 학습 중 고장: update당 {t['train_faults_per_update']:.2f}건, 활성 로봇 비율 {t['train_active_frac']:.3f}")
    ag_meta = agent_summary_metrics(m, snapshot_kind, snapshot_seed) if snapshot_kind in m.checkpoints else {}
    if ag_meta:
        lines.append(
            f"- 대표 재생 에피소드 및 에이전트 분담(`{snapshot_kind}`, 시드 {snapshot_seed}): "
            f"{ag_meta.get('steps', '?')}스텝, 최종 커버리지 {ag_meta.get('final_coverage', float('nan')):.3f}, "
            f"충돌 {ag_meta.get('total_collisions', '?')}회(종료 `{ag_meta.get('stop_reason', '?')}`), "
            f"발견 불균등 Gini {ag_meta.get('gini_discovery', float('nan')):.3f}(최소/평균 {ag_meta.get('min_over_mean_discovery', float('nan')):.2f}), "
            f"경로 중복 {ag_meta.get('mean_overlap_pct', float('nan')):.1f}%, 유휴 {ag_meta.get('mean_idle_pct', float('nan')):.1f}%, "
            f"왕복 {ag_meta.get('mean_back_forth_pct', float('nan')):.1f}%"
        )
    lines += weights_card_lines(m, snapshot_kind)
    lines += model_visual_lines(m, snapshot_kind, snapshot_seed, image_base)
    lines.append("- 메모:")
    lines += [f"  - {n}" for n in notes] if notes else ["  - (날짜와 함께 직접 적는다)"]
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------- benchmark index
def _presets():
    """sim2d.presets imports env.py (numba etc.), so it is loaded only when a signature is first needed."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from sim2d import presets
    from sim2d.faults import FaultConfig
    return presets, FaultConfig


def _as_json(v: Any) -> Any:
    if isinstance(v, str):
        try:
            return json.loads(v)
        except json.JSONDecodeError:
            return v
    return v


def condition_signature(spec: Dict[str, Any], model_cfg: Optional[Dict[str, Any]] = None,
                        execution_mode: str = "grid") -> str:
    """Canonical text of the environment a condition produces for a model, so equal environments match whatever they
    are named. Faults come only from the condition (compare_episodes sets the fault axis explicitly; no fault keys =
    none). Communication is the condition's when it sets ``comm_preset`` (with its ``comm_json``), otherwise the
    model's own training comm -- the same rule scripts/compare_episodes.py applies.

    Both are resolved to the actual config objects the way train.py builds them (preset, then a JSON laid over it; a
    fault JSON on top of "none" switches faults on), so a preset and an equivalent JSON give the same signature, and a
    disabled fault/comm config equals "off" (the environment treats them alike). The execution mode is part of it."""
    presets, FaultConfig = _presets()
    fault = presets.fault_preset(spec.get("fault_preset") or "none")
    fj = _as_json(spec.get("fault_json"))
    if fj is not None:
        fault = presets.apply_overrides(fault if fault is not None else FaultConfig(enabled=True), fj)
    fault_sig = dataclasses.asdict(fault) if fault is not None and fault.enabled else "off"
    if spec.get("comm_preset"):
        comm_preset, comm_json = spec["comm_preset"], spec.get("comm_json")
    else:
        cfg = model_cfg or {}
        comm_preset, comm_json = cfg.get("comm_preset") or "ideal", cfg.get("comm_json")
    comm = presets.comm_preset(comm_preset)
    cj = _as_json(comm_json)
    if cj is not None:
        comm = presets.apply_overrides(comm, cj)
    comm_sig = dataclasses.asdict(comm) if comm.enabled else "off"
    return json.dumps({"fault": fault_sig, "comm": comm_sig, "execution_mode": execution_mode}, sort_keys=True, default=str)


def _checkpoint_index(models: Sequence[TrainedModel]):
    """(full path -> (model key, kind), "<folder>/<file>" tail -> owner, or None when two models share the tail).
    Tails include renamed archives (<manifest label>_<commit>), so results written before a rename still resolve."""
    full: Dict[str, Tuple[str, str]] = {}
    tails: Dict[str, Optional[Tuple[str, str]]] = {}

    def add_tail(key: str, owner: Tuple[str, str]) -> None:
        tails[key] = owner if tails.get(key, owner) == owner else None   # ambiguous -> never used

    for m in models:
        for kind, path in m.checkpoints.items():
            full[str(path.resolve()).lower()] = (m.key, kind)
            add_tail(f"{path.parent.name}/{path.name}".lower(), (m.key, kind))
            if m.manifest.get("label") and m.manifest.get("git_commit"):
                add_tail(f"{m.manifest['label']}_{m.manifest['git_commit']}/{path.name}".lower(), (m.key, kind))
    return full, tails


def _resolve_checkpoint(path_text: str, index) -> Optional[Tuple[str, str]]:
    """The (model, kind) a result's checkpoint path belongs to. A path that still exists must be one of ours exactly;
    a path that no longer exists (renamed archive) resolves by its folder/file tail only when that tail is unique."""
    full, tails = index
    if not path_text:
        return None
    path = Path(path_text) if Path(path_text).is_absolute() else ROOT / path_text
    key = str(path.resolve()).lower()
    if key in full:
        return full[key]
    if path.exists():
        return None   # an existing checkpoint that is not one of ours (another checkout, an unpaired copy)
    parts = str(path_text).replace("\\", "/").split("/")
    return tails.get("/".join(parts[-2:]).lower())


def _rec_text(r: Dict[str, Any]) -> str:
    """A record's full content (minus fields derived on load) -- what decides whether a stored copy is out of date."""
    return json.dumps({k: v for k, v in r.items() if k not in ("signature", "model")}, sort_keys=True, default=str)


def load_benchmark_episodes(models: Sequence[TrainedModel], results_dir: Path = RESULTS_DIR,
                            sync: bool = True, stats: Optional[Dict[str, Any]] = None) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Every episode under results/compare_episodes/*/ that belongs to a catalogued model, as flat records.

    Returns (records, skipped) where skipped lists result folders that could not be tied to a model (other policies,
    deleted checkpoints). When the same (model, kind, evaluation environment, agents, map, seed) appears in more than one
    folder, a COMPLETE folder (compare_episodes writes summary.json only at the end) beats an incomplete one, and among
    equals the most recent folder wins -- so a rerun that is still being written never replaces a finished result. A
    half-written last line (a run in progress) is skipped.

    With ``sync`` (default) each model's own copy ``outputs/<name>/benchmark/episodes.jsonl`` is read first and merged
    with results/ by the same rule, and the merged set is written back when it changed -- so results/ can be cleaned
    without losing a model's benchmark, and a model whose results/ folder is gone is still compared. ``stats`` (a dict)
    receives counts: from_model_cache, from_results, caches_written."""
    idx = _checkpoint_index(models)
    by_key = {m.key: m for m in models}
    sig_cache: Dict[Tuple, str] = {}
    records: Dict[Tuple, Dict[str, Any]] = {}
    skipped: List[str] = []
    counts = {"from_model_cache": 0, "from_results": 0, "caches_written": 0}
    cached_keys: Dict[str, set] = {}

    def keep(rec: Dict[str, Any]) -> None:
        key = (rec["model"], rec["kind"], rec["signature"], rec["agents"], rec["map"], rec["seed"])
        if key not in records or records[key]["_rank"] <= rec["_rank"]:
            records[key] = rec

    if sync:
        for m in models:
            path = bench_dir(m.key) / "episodes.jsonl"
            if not path.exists():
                continue
            seen = set()
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                spec, mode = rec.get("spec") or {}, rec.get("execution_mode") or "grid"
                sig_key = (m.key, json.dumps(spec, sort_keys=True, default=str), mode)
                if sig_key not in sig_cache:   # re-derived, so a change in how signatures are built never strands old copies
                    sig_cache[sig_key] = condition_signature(spec, m.config, mode)
                rec.update(model=m.key, signature=sig_cache[sig_key], _rank=tuple(rec.get("_rank") or (False, "")))
                keep(rec)
                seen.add(_rec_text(rec))
                counts["from_model_cache"] += 1
            cached_keys[m.key] = seen
    if not results_dir.is_dir():
        results_dir = Path("__missing__")
    for d in (sorted(results_dir.iterdir()) if results_dir.is_dir() else []):
        grid = _read_json(d / "grid.json")
        eps_path = d / "episodes.jsonl"
        if not grid or not eps_path.exists() or grid.get("policy") != "trained":
            skipped.append(d.name)
            continue
        owner = _resolve_checkpoint(grid.get("checkpoint"), idx)
        if owner is None:
            skipped.append(d.name)
            continue
        specs = {c["name"]: c for c in (grid.get("conditions") or [])}
        started = str(grid.get("started_at") or "")
        complete = (d / "summary.json").exists()
        rank = (complete, started)
        for line in eps_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue   # the line being written right now
            name = e.get("condition") or e.get("fault_preset") or "none"
            spec = specs.get(name) or {"fault_preset": e.get("fault_preset"), "fault_json": None}
            mode = str(grid.get("execution_mode") or "grid")
            sig_key = (owner[0], json.dumps(spec, sort_keys=True, default=str), mode)
            if sig_key not in sig_cache:
                sig_cache[sig_key] = condition_signature(spec, by_key[owner[0]].config, mode)
            rec = {
                "model": owner[0], "kind": owner[1], "condition": name, "signature": sig_cache[sig_key],
                "agents": int(e.get("agent_count") or 0), "map": e.get("map_tiles"), "seed": int(e["seed"]),
                "steps": int(e["steps"]), "success": e.get("outcome") == "success", "outcome": e.get("outcome"),
                "coverage": float(e.get("final_coverage") or 0.0), "collisions": int(e.get("total_collisions") or 0),
                "collision_counts": {k: int(v) for k, v in (e.get("collision_counts") or {}).items()},
                "faults": len(e.get("observed_fault_events") or []),
                "fault_steps": [int(ev.get("step", -1)) for ev in (e.get("observed_fault_events") or [])],
                "fault_causes": [str(ev.get("cause")) for ev in (e.get("observed_fault_events") or [])],
                "explored_free": int(e.get("final_explored_free") or 0),
                "travel_cells": int(sum(e.get("agent_travel_cells_approx") or [])),
                "travel_reconstruction_failed": int(sum(bool(x) for x in (e.get("path_after_reconstruction_failed") or []))),
                "result": d.name, "started": started, "_rank": rank, "spec": spec, "execution_mode": mode,
            }
            keep(rec)
            counts["from_results"] += 1
    if sync:   # write each model's merged set back to outputs/<name>/benchmark/episodes.jsonl when it changed
        by_model: Dict[str, List[Dict[str, Any]]] = {}
        for rec in records.values():
            by_model.setdefault(rec["model"], []).append(rec)
        for key_, recs in by_model.items():
            if {_rec_text(r) for r in recs} == cached_keys.get(key_):
                continue   # identical content (not just identity) -> nothing to write
            path = bench_dir(key_) / "episodes.jsonl"
            # another notebook may have written since we read it: merge its current content in before replacing
            merged = {(r["kind"], r["signature"], r["agents"], r["map"], r["seed"]): r for r in recs}
            if path.exists():
                for line in path.read_text(encoding="utf-8").splitlines():
                    try:
                        old = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    spec, mode = old.get("spec") or {}, old.get("execution_mode") or "grid"
                    sig = condition_signature(spec, by_key[key_].config, mode)
                    old.update(model=key_, signature=sig, _rank=tuple(old.get("_rank") or (False, "")))
                    k = (old["kind"], sig, old["agents"], old["map"], old["seed"])
                    if k not in merged or merged[k]["_rank"] < old["_rank"]:
                        merged[k] = old
            _atomic_write_text(path, "".join(
                json.dumps({kk: vv for kk, vv in r.items() if kk not in ("signature", "model")}, ensure_ascii=False, default=str) + "\n"
                for r in sorted(merged.values(), key=lambda r: (r["kind"], r["condition"], r["seed"]))))
            counts["caches_written"] += 1
    if stats is not None:
        stats.update(counts)
    return list(records.values()), skipped


# ------------------------------------------------------------------------------------------------------- suites
@dataclass
class Suite:
    """A common benchmark: the same robots, map, evaluation seeds and named conditions for every model in a group."""
    name: str
    group: str                       # TrainedModel.group the suite applies to
    agents: int
    map_tiles: str                   # e.g. "5x5"
    seeds: int = 20
    seed_base: int = 20000           # never overlaps the training-time eval seeds (10007~)
    conditions: Dict[str, Dict[str, Any]] = field(default_factory=lambda: {"none": {}})
    execution_mode: str = "grid"

    def signature_names(self, model_cfg: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
        """Environment signature -> condition name, resolved for one model (its comm fills conditions without one)."""
        return {condition_signature(spec, model_cfg, self.execution_mode): name for name, spec in self.conditions.items()}

    def seed_list(self) -> List[int]:
        return list(range(self.seed_base, self.seed_base + self.seeds))


def suite_records(records: Iterable[Dict[str, Any]], suite: Suite, models: Sequence[TrainedModel]) -> List[Dict[str, Any]]:
    """Records of the suite's group that belong to the suite, renamed to the suite's condition names."""
    sigs = {m.key: suite.signature_names(m.config) for m in models if m.group == suite.group}
    seeds = set(suite.seed_list())
    out = []
    for r in records:
        sig = sigs.get(r["model"])
        if sig and r["agents"] == suite.agents and r["map"] == suite.map_tiles and r["seed"] in seeds and r["signature"] in sig:
            out.append({**r, "condition": sig[r["signature"]], "suite": suite.name})
    return out


def contract_warnings(models: Sequence[TrainedModel], suite: Suite) -> List[str]:
    """Settings that change what "success" and "steps" mean must agree across the models a suite compares:
    max_episode_steps (the step cap), target_coverage (success), map size. Returns one line per disagreement."""
    ms = [m for m in models if m.group == suite.group]
    out = []
    for field_name in ("max_episode_steps", "target_coverage", "map_width", "map_height"):
        values = {}
        for m in ms:
            values.setdefault(m.config.get(field_name), []).append(m.short)
        if len(values) > 1:
            out.append(f"{field_name}: " + "; ".join(f"{v} <- {', '.join(names)}" for v, names in values.items()))
    return out


def coverage_status(models: Sequence[TrainedModel], records: Sequence[Dict[str, Any]], suite: Suite,
                    kinds: Sequence[str] = ("best", "last")) -> List[Dict[str, Any]]:
    """For each (model in the suite's group, kind): how many of the suite's (condition, seed) cells have results."""
    recs = suite_records(records, suite, models)
    have = {(r["model"], r["kind"], r["condition"], r["seed"]) for r in recs}
    need = len(suite.conditions) * suite.seeds
    rows = []
    for m in models:
        if m.group != suite.group:
            continue
        for k in kinds:
            if k not in m.checkpoints:
                continue
            n = sum((m.key, k, c, s) in have for c in suite.conditions for s in suite.seed_list())
            missing = [c for c in suite.conditions if any((m.key, k, c, s) not in have for s in suite.seed_list())]
            rows.append({"model": m.key, "short": m.short, "kind": k, "done": n, "needed": need, "missing_conditions": missing})
    return rows


# ------------------------------------------------------------------------------------------------------- tables
def cell_stats(recs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    if not recs:
        return {}
    steps = [r["steps"] for r in recs]
    ok = [r["steps"] for r in recs if r["success"]]
    robot_steps = sum(r["steps"] * r["agents"] for r in recs)
    high = [r for r in recs if r["collisions"] >= HIGH_COLLISIONS]
    return {
        "n": len(recs), "success": sum(r["success"] for r in recs), "success_rate": sum(r["success"] for r in recs) / len(recs),
        "steps_median": statistics.median(steps),                                  # all episodes (failures count as their last step)
        "steps_success_median": statistics.median(ok) if ok else None,            # successful episodes only
        "truncated": sum(r["outcome"] == "truncated_horizon" for r in recs),
        "coverage_mean": statistics.fmean(r["coverage"] for r in recs),
        "coverage_fail_mean": (statistics.fmean(r["coverage"] for r in recs if not r["success"])
                               if any(not r["success"] for r in recs) else None),
        "collisions_median": statistics.median(r["collisions"] for r in recs),
        "agent_collisions_mean": statistics.fmean(r.get("collision_counts", {}).get("agent", 0) for r in recs),
        "high_collision_rate": len(high) / len(recs),
        "high_collision_success": sum(r["success"] for r in high),
        "deadlock_rate": len(high) / len(recs),                                    # older name of high_collision_rate
        "faults_mean": statistics.fmean(r["faults"] for r in recs),
        "faults_per_1k_robot_steps": 1000.0 * sum(r["faults"] for r in recs) / robot_steps if robot_steps else 0.0,
        "travel_per_explored": (sum(r.get("travel_cells", 0) for r in recs) / max(1, sum(r.get("explored_free", 0) for r in recs))),
    }


def _one_suite(recs: Sequence[Dict[str, Any]]) -> None:
    """matrix()/paired() group by condition NAME, which is only unambiguous inside one suite's records."""
    suites = {r.get("suite") for r in recs}
    if None in suites or len(suites) > 1:
        raise ValueError(f"pass the records of exactly one suite (suite_records(...)); got suites {sorted(map(str, suites))}")


def matrix(recs: Sequence[Dict[str, Any]], rows: Sequence[Tuple[str, str]], conditions: Sequence[str]) -> Dict[Tuple, Dict[str, Any]]:
    """(model, kind, condition) -> cell_stats, from ONE suite's records (suite_records)."""
    if recs:
        _one_suite(recs)
    out = {}
    for model, kind in rows:
        for c in conditions:
            out[(model, kind, c)] = cell_stats([r for r in recs if r["model"] == model and r["kind"] == kind and r["condition"] == c])
    return out


def paired(recs: Sequence[Dict[str, Any]], a: Tuple[str, str], b: Tuple[str, str], condition: str) -> Dict[str, Any]:
    """Seed-paired comparison of b against reference a under one condition: per-seed step differences (b - a).
    ``recs`` must be ONE suite's records (suite_records)."""
    if recs:
        _one_suite(recs)
    ra = {r["seed"]: r for r in recs if (r["model"], r["kind"]) == a and r["condition"] == condition}
    rb = {r["seed"]: r for r in recs if (r["model"], r["kind"]) == b and r["condition"] == condition}
    common = sorted(set(ra) & set(rb))
    if not common:
        return {"n": 0}
    d = [rb[s]["steps"] - ra[s]["steps"] for s in common]
    trans = {"both_success": 0, "both_fail": 0, "ref_only": 0, "model_only": 0}
    for s in common:
        a_ok, b_ok = ra[s]["success"], rb[s]["success"]
        trans["both_success" if a_ok and b_ok else "both_fail" if not (a_ok or b_ok) else "ref_only" if a_ok else "model_only"] += 1
    return {
        "n": len(common), "seeds": common, "transitions": trans, "diffs": d, "median_dsteps": statistics.median(d),
        "fewer": sum(x < 0 for x in d), "more": sum(x > 0 for x in d), "same": sum(x == 0 for x in d),
        "dsuccess": sum(rb[s]["success"] for s in common) - sum(ra[s]["success"] for s in common),
        "dcoverage": statistics.fmean(rb[s]["coverage"] - ra[s]["coverage"] for s in common),
    }


def paired_bootstrap(recs: Sequence[Dict[str, Any]], a: Tuple[str, str], b: Tuple[str, str], condition: str,
                     n_boot: int = 2000, seed: int = 0) -> Dict[str, Any]:
    """Seed-paired bootstrap (resampling evaluation seeds) of b - a for the success rate and the mean final coverage:
    point estimate and 95% percentile interval. The interval covers evaluation-seed noise for THESE checkpoints only,
    not training-seed variation."""
    import numpy as np
    if recs:
        _one_suite(recs)
    ra = {r["seed"]: r for r in recs if (r["model"], r["kind"]) == a and r["condition"] == condition}
    rb = {r["seed"]: r for r in recs if (r["model"], r["kind"]) == b and r["condition"] == condition}
    common = sorted(set(ra) & set(rb))
    if len(common) < 2:
        return {"n": len(common)}
    ds = np.array([float(rb[s]["success"]) - float(ra[s]["success"]) for s in common])
    dc = np.array([rb[s]["coverage"] - ra[s]["coverage"] for s in common])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(common), size=(n_boot, len(common)))
    bs, bc = ds[idx].mean(axis=1), dc[idx].mean(axis=1)
    return {"n": len(common), "dsuccess_rate": float(ds.mean()), "dsuccess_ci": tuple(np.percentile(bs, [2.5, 97.5]).tolist()),
            "dcoverage": float(dc.mean()), "dcoverage_ci": tuple(np.percentile(bc, [2.5, 97.5]).tolist())}


def write_csv(rows: Sequence[Dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# ------------------------------------------------------------------------------------------------------- runner
def benchmark_command(m: TrainedModel, kind: str, suite: Suite, conditions_file: Path, python: str = sys.executable,
                      out_dir: Optional[Path] = None, stamp: str = "") -> List[str]:
    # a time stamp in the tag: a repeated run writes a new folder instead of overwriting an earlier one (the index
    # keeps the most recent result for each episode)
    tag = f"bench_{suite.name}_{m.key}_{kind}" + (f"_{stamp}" if stamp else "")
    return [python, "-u", str(ROOT / "scripts" / "compare_episodes.py"), "--policy", "trained",
            "--checkpoint", str(m.checkpoints[kind]), "--agent-counts", str(suite.agents), "--map-tiles", suite.map_tiles,
            "--conditions", str(conditions_file), "--seeds-per-cell", str(suite.seeds), "--seed-base", str(suite.seed_base),
            "--execution-mode", suite.execution_mode, "--no-cuda", "--out-dir", str(out_dir or RESULTS_DIR), "--tag", tag]


def _write_conditions(suite: Suite, conditions_dir: Path) -> Path:
    """outputs/benchmark/suites/<suite>.json, rewritten only when its content differs (several evaluations may read it)."""
    path = conditions_dir / f"{suite.name}.json"
    text = json.dumps(suite.conditions, indent=2)
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        _atomic_write_text(path, text)
    return path


def run_benchmark(m: TrainedModel, kind: str, suite: Suite, conditions_dir: Path, log_dir: Optional[Path] = None,
                  dry_run: bool = True, python: str = sys.executable) -> Optional[int]:
    """Run compare_episodes for one (model, kind, suite) on the CPU at idle priority, echoing its per-cell summary lines.

    Every suite condition is read from a .json file (inline JSON does not survive PowerShell 5.1). The child gets
    CUDA_VISIBLE_DEVICES='' (never -1, which crashes torch here) and 2 BLAS threads; NUMBA_CACHE_DIR is left alone."""
    stamp = time.strftime("%Y%m%d_%H%M%S") + f"_{os.getpid()}"
    while (RESULTS_DIR / f"bench_{suite.name}_{m.key}_{kind}_{stamp}").exists():
        stamp += "x"   # two launches in the same second: never share a result folder or log
    cond_file = conditions_dir / f"{suite.name}.json"
    cmd = benchmark_command(m, kind, suite, cond_file, python=python, stamp=stamp)
    log_path = (log_dir or model_logs_dir(m.key)) / f"nb04_bench_{suite.name}_{kind}_{stamp}.log"
    if dry_run:
        print("$", " ".join(cmd))
        print("log:", log_path, "(dry run - not started, nothing written)")
        return None
    _write_conditions(suite, conditions_dir)
    started = time.time()
    print(f"[{m.short} {kind}] start -> {log_path}")
    rc = _run_idle(cmd, log_path, show=("agents=", "Traceback", "Error"), prefix=f"[{m.short} {kind}] ")
    print(f"[{m.short} {kind}] exit {rc} ({(time.time() - started) / 60:.1f} min)")
    return rc


def run_benchmarks(jobs: Sequence[Tuple[Suite, TrainedModel, str]], conditions_dir: Path, dry_run: bool = True,
                   workers: int = 1, python: str = sys.executable) -> List[Optional[int]]:
    """Run several (suite, model, kind) evaluations, at most ``workers`` at the same time (each one its own idle-priority
    process). Interrupting (KeyboardInterrupt) terminates every evaluation still running."""
    if dry_run or workers <= 1:
        return [run_benchmark(m, k, s, conditions_dir, dry_run=dry_run, python=python) for s, m, k in jobs]
    for s in {s.name: s for s, _, _ in jobs}.values():
        _write_conditions(s, conditions_dir)   # once, before any evaluation reads it
    from concurrent.futures import ThreadPoolExecutor
    ex = ThreadPoolExecutor(max_workers=workers)
    futures = [ex.submit(run_benchmark, m, k, s, conditions_dir, None, False, python) for s, m, k in jobs]
    try:
        return [f.result() for f in futures]
    except KeyboardInterrupt:
        for f in futures:
            f.cancel()
        for proc in list(_ACTIVE_PROCS):
            proc.terminate()
        raise
    finally:
        ex.shutdown(wait=False)


# ------------------------------------------------------------------------------------------------------- snapshots
def episode_dir(m: TrainedModel, kind: str, seed: int = 7) -> Path:
    """Where notebook 02 keeps a replay of this model: outputs/<key>/episode (best, seed 7), episode_last, ..._seed<N>."""
    return OUTPUTS_DIR / m.key / ("episode" + ("" if kind == "best" else f"_{kind}") + ("" if seed == 7 else f"_seed{seed}"))


def snapshot_path(m: TrainedModel, kind: str, seed: int = 7) -> Path:
    """outputs/<name>/benchmark/snapshot_<kind>_s<seed>.png"""
    return bench_dir(m.key) / f"snapshot_{kind}_s{seed}.png"


_ACTIVE_PROCS: set = set()   # child processes started by _run_idle and still running (terminated on interrupt)


def _run_idle(cmd: List[str], log_path: Path, show: Sequence[str] = ("Traceback", "Error"), prefix: str = "") -> int:
    """Run cmd on the CPU at idle process priority (Windows), logging everything and echoing (with ``prefix``) the lines
    that contain one of ``show``."""
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "OMP_NUM_THREADS": "2", "MKL_NUM_THREADS": "2",
           "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    flags = getattr(subprocess, "IDLE_PRIORITY_CLASS", 0) if sys.platform == "win32" else 0
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log_f:
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", creationflags=flags)
        _ACTIVE_PROCS.add(proc)
        try:
            for line in proc.stdout:
                log_f.write(line)
                if any(s in line for s in show):
                    print(prefix + line.rstrip(), flush=True)
        except KeyboardInterrupt:
            proc.terminate()
            proc.wait(timeout=30)
            raise
        finally:
            rc = proc.wait()
            _ACTIVE_PROCS.discard(proc)
        return rc


def render_episode(m: TrainedModel, kind: str = "last", seed: int = 7, log_dir: Optional[Path] = None,
                   dry_run: bool = True, python: str = sys.executable) -> Optional[int]:
    """Replay one episode of model ``m`` with visualize_episode.py under its own training condition (faults/comm from
    the checkpoint), argmax, no GIF and no per-step frames -- only initial_map.png, final_map.png, summary.json and
    trajectory.csv are kept, in the same folder notebook 02 uses. Like visualize_episode itself it runs until the
    target coverage or a coverage plateau (not capped at the 120-step training horizon)."""
    if kind not in m.checkpoints:
        print(f"{m.key}: no {kind} checkpoint")
        return None
    out = episode_dir(m, kind, seed)
    cmd = [python, "-u", str(ROOT / "visualize_episode.py"), "--policy", "trained", "--checkpoint", str(m.checkpoints[kind]),
           "--seed", str(seed), "--out-dir", str(out), "--no-frames", "--no-cuda"]
    if dry_run:
        print("$", " ".join(cmd), "(dry run)")
        return None
    log_path = (log_dir or model_logs_dir(m.key)) / f"nb04_snapshot_{kind}_s{seed}.log"
    return _run_idle(cmd, log_path)


def compose_snapshot(m: TrainedModel, kind: str = "last", seed: int = 7) -> Optional[Path]:
    """outputs/benchmark/snapshots/<key>_<kind>_s<seed>.png: initial (left) and final (right) map side by side, titled
    with the episode's steps, coverage, collisions and why it stopped. None if the replay does not exist yet."""
    src = episode_dir(m, kind, seed)
    first, last = src / "initial_map.png", src / "final_map.png"
    if not (first.exists() and last.exists()):
        return None
    out = snapshot_path(m, kind, seed)
    sources = [first, last] + ([src / "summary.json"] if (src / "summary.json").exists() else [])
    if out.exists() and out.stat().st_mtime >= max(s.stat().st_mtime for s in sources):
        return out   # already made from this replay (maps and the summary used in the title)
    from matplotlib.figure import Figure
    import matplotlib.image as mpimg
    s = _read_json(src / "summary.json")
    fig = Figure(figsize=(14, 4.6))
    axes = fig.subplots(1, 2)
    for ax, img, title in ((axes[0], first, "initial (after reset)"), (axes[1], last, "final")):
        ax.imshow(mpimg.imread(str(img)))
        ax.set_title(title, fontsize=10)
        ax.axis("off")
    fig.suptitle(f"{m.short} {kind} | seed {seed} | {s.get('num_agents', m.num_agents)} robots | "
                 f"{s.get('steps', '?')} steps, coverage {s.get('final_coverage', float('nan')):.3f}, "
                 f"collisions {s.get('total_collisions', '?')}, stop: {s.get('stop_reason', '?')}", fontsize=10)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=110, bbox_inches="tight")
    return out


def write_card(m: TrainedModel, snapshot_kind: str = "last", snapshot_seed: int = 7, notes: Sequence[str] = ()) -> Path:
    """outputs/<name>/benchmark/card.md: the model card draft (same text 2.4 prints)."""
    path = bench_dir(m.key) / "card.md"
    # the snapshot sits next to card.md, so the image path is just its file name there
    _atomic_write_text(path, model_card_markdown(m, snapshot_kind, snapshot_seed, notes, image_base=""))
    return path


# ---------------------------------------------------------------------------- reuse-first training/episode/agent visuals
def training_dir(m: TrainedModel) -> Path:
    """outputs/<key>/training/ -- shared with notebook 02."""
    return OUTPUTS_DIR / m.key / "training"


def agents_dir(m: TrainedModel, kind: str = "last", seed: int = 7) -> Path:
    """outputs/<key>/agents (best, seed 7), agents_last, ..._seed<N> -- shared with notebook 02."""
    return OUTPUTS_DIR / m.key / ("agents" + ("" if kind == "best" else f"_{kind}") + ("" if seed == 7 else f"_seed{seed}"))


# 1x2 pair figures composed from existing individual PNGs: name -> ((file, title), (file, title)); training_dir files
PAIR_SPECS: Dict[str, Tuple[Tuple[str, str], Tuple[str, str]]] = {
    "progress_a": (("train_coverage.png", "Train Coverage"), ("eval_coverage.png", "Eval Coverage")),
    "progress_b": (("eval_steps.png", "Eval Steps"), ("train_invalid_collisions.png", "Train Invalid Goals & Collisions")),
    "ppo_a": (("train_reward.png", "Train Return"), ("train_entropy.png", "Policy Entropy")),
    "ppo_b": (("train_value_loss.png", "Value Loss"), ("train_approx_kl.png", "Approx KL")),
    "ppo_c": (("train_policy_loss.png", "Policy Loss"), ("eval_reward.png", "Eval Return")),
}
AGENT_SINGLE_PNGS = (   # agents_<kind>/ images shown one per line, in this order (status_timeline only exists for fault runs)
    "exploration_area_bar.png", "contribution_distribution.png", "agent_exploration_curves.png", "agent_reward_curves.png",
    "visit_density_idle.png", "pair_distance.png", "pair_overlap_heatmap.png", "status_timeline.png",
)


def pair_path(m: TrainedModel, name: str) -> Path:
    """outputs/<key>/benchmark/pair_<name>.png: a 1x2 strip of two training plots (PAIR_SPECS)."""
    return bench_dir(m.key) / f"pair_{name}.png"


def episode_pair_path(m: TrainedModel, kind: str = "last", seed: int = 7) -> Path:
    """outputs/<key>/benchmark/pair_episode_<kind>_s<seed>.png: episode coverage curve + episode reward curve (1x2)."""
    return bench_dir(m.key) / f"pair_episode_{kind}_s{seed}.png"


def ensure_training_plots(m: TrainedModel, regenerate: bool = False, smooth: int = 5) -> str:
    """Ensure outputs/<key>/training/ has Notebook 02's individual training & PPO diagnostic plots.

    Reuses existing files when summary.json and PNGs are newer than runs/<run>/metrics.csv. Otherwise generates only
    missing/outdated files directly from runs/<run>/metrics.csv without re-running any simulation."""
    metrics_csv = m.run_dir / "metrics.csv"
    if not metrics_csv.exists():
        return "missing_source"
    out = training_dir(m)
    out.mkdir(parents=True, exist_ok=True)
    src_mtime = metrics_csv.stat().st_mtime
    expected = ("summary.json", "summary.txt", "train_reward.png", "train_coverage.png",
                "eval_reward.png", "eval_coverage.png", "train_invalid_collisions.png",
                "train_policy_loss.png", "train_value_loss.png", "train_entropy.png", "train_approx_kl.png")
    if (not regenerate and (out / "summary.json").exists()
            and (out / "summary.json").stat().st_mtime >= src_mtime
            and all((out / f).exists() for f in ("train_reward.png", "train_coverage.png", "eval_coverage.png"))):
        return "reused"
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import analyze_logs as al
    rows = al.load_rows([metrics_csv])
    if not rows:
        return "missing_source"
    summary = al.summarize(rows)
    if regenerate or not (out / "summary.json").exists() or (out / "summary.json").stat().st_mtime < src_mtime:
        al.write_summary_files(summary, out)
    specs = (
        ("train", "reward", "train_reward.png", "episode return"),
        ("train", "coverage", "train_coverage.png", "coverage"),
        ("eval", "reward", "eval_reward.png", "eval mean reward"),
        ("eval", "coverage", "eval_coverage.png", "eval coverage"),
        ("eval", "steps", "eval_steps.png", "eval steps"),
        ("train", "policy_loss", "train_policy_loss.png", "policy loss"),
        ("train", "value_loss", "train_value_loss.png", "value loss"),
        ("train", "entropy", "train_entropy.png", "entropy"),
        ("train", "approx_kl", "train_approx_kl.png", "approx KL"),
    )
    for mode, key, fname, ylabel in specs:
        p = out / fname
        if regenerate or not p.exists() or p.stat().st_mtime < src_mtime:
            al.plot_metric(rows, mode, key, p, smooth=smooth, ylabel=ylabel)
    p_ic = out / "train_invalid_collisions.png"
    if regenerate or not p_ic.exists() or p_ic.stat().st_mtime < src_mtime:
        al.plot_two_train_metrics(rows, "invalid_goals", "collisions", p_ic, smooth=smooth)
    return "generated"


def ensure_agent_artifacts(m: TrainedModel, kind: str = "last", seed: int = 7, regenerate: bool = False) -> str:
    """Ensure outputs/<key>/agents_<kind>/ has Notebook 02's per-agent plots and agent_comparison.csv.

    Reuses existing files when present and newer than episode_<kind>/trajectory.csv; otherwise generates missing files
    directly from the existing trajectory.csv and known_map_final.npy without running any simulation."""
    edir = episode_dir(m, kind, seed)
    traj_path = edir / "trajectory.csv"
    if not traj_path.exists():
        return "missing_replay"
    adir = agents_dir(m, kind, seed)
    adir.mkdir(parents=True, exist_ok=True)
    src_mtime = traj_path.stat().st_mtime
    core_files = ("agent_comparison.csv", "exploration_area_bar.png", "pair_overlap_heatmap.png",
                  "pair_distance.png", "visit_density_idle.png")
    if (not regenerate and all((adir / f).exists() and (adir / f).stat().st_mtime >= src_mtime for f in core_files)):
        return "reused"

    import numpy as np
    from matplotlib.figure import Figure
    from matplotlib.colors import BoundaryNorm, ListedColormap, LogNorm, Normalize, TwoSlopeNorm

    with traj_path.open(encoding="utf-8") as f:
        traj_rows = list(csv.DictReader(f))
    if not traj_rows:
        return "missing_replay"
    n_agents = sum(1 for k in traj_rows[0] if k.startswith("agent") and k.endswith("_x"))
    if n_agents <= 0:
        return "missing_replay"
    pos = np.array([[[int(r[f"agent{a}_x"]), int(r[f"agent{a}_y"])] for a in range(n_agents)] for r in traj_rows])
    steps_x = np.array([int(r["step"]) for r in traj_rows])

    def _per_agent(field, cast=float):
        if traj_rows[0].get(f"agent0_{field}", "") == "":
            return None
        return np.array([[cast(r[f"agent{a}_{field}"]) for a in range(n_agents)] for r in traj_rows])

    reward = _per_agent("reward")
    disc = _per_agent("discovered")
    moved = _per_agent("moved", int)
    status = _per_agent("status", int)
    has_agent_metrics = reward is not None and disc is not None

    agent_colors = ["tab:blue", "tab:orange", "tab:green", "tab:red", "tab:purple", "tab:brown", "tab:pink", "tab:olive"]
    many_agents = n_agents > 16
    overlap_radius = 2
    proximity_cells = 4.0

    def agent_color(a: int) -> str:
        return agent_colors[a % len(agent_colors)]

    def plot_per_agent(ax, series, ylabel, title):
        if n_agents <= 16:
            for a in range(n_agents):
                ax.plot(steps_x, series[:, a], color=agent_color(a), lw=1.4, label=f"agent {a}")
            ax.legend(fontsize=7, ncol=1 if n_agents <= 8 else 2, loc="upper left", bbox_to_anchor=(1.01, 1.0))
        else:
            for a in range(n_agents):
                ax.plot(steps_x, series[:, a], color=agent_color(a), lw=0.6, alpha=0.35)
            lo, hi = np.percentile(series, [10, 90], axis=1)
            ax.fill_between(steps_x, lo, hi, color="gray", alpha=0.3, label="10-90% of agents")
            ax.plot(steps_x, series.mean(axis=1), color="black", lw=2.0, label="mean")
            ax.legend(fontsize=8, loc="upper left")
        ax.set_xlabel("step")
        ax.set_ylabel(ylabel)
        ax.set_title(title, fontsize=11)
        ax.grid(alpha=0.3)

    def agent_yticks(ax):
        if n_agents <= 16:
            ax.set_yticks(range(n_agents))
            ax.set_yticklabels([f"agent {a}" for a in range(n_agents)], fontsize=8)

    footprints = [{(int(x), int(y)) for x, y in pos[:, a]} for a in range(n_agents)]
    dilated = [{(x + dx, y + dy) for x, y in fp for dx in range(-overlap_radius, overlap_radius + 1)
                for dy in range(-overlap_radius, overlap_radius + 1)} for fp in footprints]
    others_union = [set().union(*(dilated[b] for b in range(n_agents) if b != a)) if n_agents > 1 else set()
                    for a in range(n_agents)]
    redundant = [dilated[a] & others_union[a] for a in range(n_agents)]
    redundant_pct = [100.0 * len(redundant[a]) / max(1, len(dilated[a])) for a in range(n_agents)]

    # 1. exploration_area_bar.png
    p_bar = adir / "exploration_area_bar.png"
    if regenerate or not p_bar.exists() or p_bar.stat().st_mtime < src_mtime:
        fig = Figure(figsize=(max(8.5, 0.6 * n_agents) if not many_agents else max(7.0, 0.2 * n_agents), 4.6))
        ax = fig.subplots()
        x = np.arange(n_agents)
        own = [len(footprints[a]) for a in range(n_agents)]
        ax.bar(x, own, color=[agent_color(a) for a in range(n_agents)])
        ax.axhline(float(np.mean(own)), color="black", ls="--", lw=1.0, alpha=0.7)
        ax.text(1.0, float(np.mean(own)), f" mean {np.mean(own):.0f}", transform=ax.get_yaxis_transform(),
                ha="left", va="center", fontsize=8)
        if not many_agents:
            for a in range(n_agents):
                ax.text(a, own[a] + max(own) * 0.02, f"{redundant_pct[a]:.0f}%", ha="center", fontsize=9)
            ax.set_xticks(x)
            ax.set_xticklabels([str(a) for a in range(n_agents)])   # numbers only; the word "Agent" sits left of this row
        # "Agent" label to the left of the tick-number row
        ax.annotate("Agent", xy=(0.0, 0.0), xycoords="axes fraction", xytext=(-8, -10 if not many_agents else -22),
                    textcoords="offset points", ha="right", va="center", fontsize=10)
        ax.set_ylabel("Unique cells visited (at decision ends)")
        title = "Per-agent exploration area and path overlap"
        title += (f"\n(number above each bar = % of the agent's +/-{overlap_radius}-cell path corridor also covered by other agents)" if not many_agents
                  else f"\n(mean overlap with others {np.mean(redundant_pct):.0f}%, +/-{overlap_radius}-cell corridor)")
        ax.set_title(title, fontsize=10.5)
        ax.set_ylim(0, max(own) * 1.12 if own else 1.0)
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        fig.savefig(p_bar, dpi=150, bbox_inches="tight")

    # 2. pair_overlap_heatmap.png & pair_overlap_matrix.csv
    overlap_matrix = np.zeros((n_agents, n_agents), dtype=int)
    for a in range(n_agents):
        for b in range(a + 1, n_agents):
            overlap_matrix[a, b] = overlap_matrix[b, a] = len(dilated[a] & dilated[b])
    p_ov = adir / "pair_overlap_heatmap.png"
    if regenerate or not p_ov.exists() or p_ov.stat().st_mtime < src_mtime:
        side = min(12.0, max(5.0, 0.15 * n_agents))
        fig = Figure(figsize=(side * 1.15, side * 0.95))
        ax = fig.subplots()
        im = ax.imshow(overlap_matrix, cmap="Reds")
        if n_agents <= 12:
            ax.set_xticks(range(n_agents))
            ax.set_yticks(range(n_agents))
            ax.set_xticklabels([f"agent {a}" for a in range(n_agents)])
            ax.set_yticklabels([f"agent {a}" for a in range(n_agents)])
            vmax = overlap_matrix.max() or 1
            for a in range(n_agents):
                for b in range(n_agents):
                    if a != b:
                        ax.text(b, a, str(overlap_matrix[a, b]), ha="center", va="center",
                                color="white" if overlap_matrix[a, b] > vmax / 2 else "black")
        else:
            ax.set_xlabel("agent index")
            ax.set_ylabel("agent index")
        ax.set_title(f"Pairwise path overlap\n(cells within radius {overlap_radius})", fontsize=11)
        fig.colorbar(im, ax=ax, label="Overlap cell count")
        fig.tight_layout()
        fig.savefig(p_ov, dpi=150, bbox_inches="tight")
        with (adir / "pair_overlap_matrix.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["agent"] + [f"agent{b}" for b in range(n_agents)])
            for a in range(n_agents):
                w.writerow([f"agent{a}"] + overlap_matrix[a].tolist())

    # 3. pair_distance.png
    diff = pos[:, :, None, :] - pos[:, None, :, :]
    dist = np.sqrt((diff ** 2).sum(-1)).astype(float)
    dist[:, np.arange(n_agents), np.arange(n_agents)] = np.inf
    nn_dist = dist.min(axis=2)
    p_dist = adir / "pair_distance.png"
    if regenerate or not p_dist.exists() or p_dist.stat().st_mtime < src_mtime:
        if n_agents <= 8:
            fig = Figure(figsize=(10.0, 3.5))
            ax = fig.subplots()
            for a in range(n_agents):
                for b in range(a + 1, n_agents):
                    ax.plot(steps_x, dist[:, a, b], label=f"{a}-{b}", alpha=0.85)
            ax.axhline(proximity_cells, color="gray", linestyle="--", linewidth=1, label="Proximity penalty starts (4 cells)")
            ax.set_ylabel("Distance (cells)")
            ax.set_title("Pairwise agent distance over time")
            n_pairs = n_agents * (n_agents - 1) // 2
            ax.legend(fontsize=8, ncol=1 if n_pairs <= 10 else 2, loc="upper left", bbox_to_anchor=(1.01, 1.0))
        else:
            fig = Figure(figsize=(9.0, 3.5))
            ax = fig.subplots()
            ax.plot(steps_x, nn_dist.min(axis=1), label="min nearest-neighbour distance", color="tab:red")
            ax.plot(steps_x, np.median(nn_dist, axis=1), label="median nearest-neighbour distance", color="tab:blue")
            ax.axhline(proximity_cells, color="gray", linestyle="--", linewidth=1, label="Proximity penalty starts (4 cells)")
            ax.set_ylabel("Distance (cells)")
            ax2 = ax.twinx()
            ax2.plot(steps_x, 100.0 * (nn_dist < proximity_cells).mean(axis=1), color="tab:green", alpha=0.6,
                     label="agents within 4 cells of another (%)")
            ax2.set_ylabel("Agents near another (%)")
            ax.set_title(f"Agent spacing over time ({n_agents} agents)")
            lines_a, labels_a = ax.get_legend_handles_labels()
            lines_b, labels_b = ax2.get_legend_handles_labels()
            ax.legend(lines_a + lines_b, labels_a + labels_b, fontsize=8, loc="upper left", bbox_to_anchor=(1.12, 1.0))
        ax.set_xlabel("step")
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(p_dist, dpi=150, bbox_inches="tight")

    # 4. agent_reward_curves.png
    if has_agent_metrics:
        p_rew = adir / "agent_reward_curves.png"
        if regenerate or not p_rew.exists() or p_rew.stat().st_mtime < src_mtime:
            cum_reward = np.cumsum(reward, axis=0)
            fig = Figure(figsize=(15.0, 4.3))
            axes = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.15, 1]})
            plot_per_agent(axes[0], cum_reward, "cumulative reward", "Cumulative reward per agent")
            ax = axes[1]
            succeeded = _read_json(edir / "summary.json").get("stop_reason") == "target_coverage"
            body = reward[:-1] if succeeded and len(reward) > 1 else reward
            lim = float(np.abs(body).max()) if len(body) else 0.0
            lim = lim or float(np.abs(reward).max()) or 1.0
            im = ax.imshow(reward.T, aspect="auto", cmap="RdBu_r", norm=TwoSlopeNorm(vcenter=0.0, vmin=-lim, vmax=lim),
                           extent=(steps_x[0] - 0.5, steps_x[-1] + 0.5, n_agents - 0.5, -0.5), interpolation="nearest")
            ax.set_xlabel("step")
            ax.set_ylabel("agent index")
            agent_yticks(ax)
            ax.set_title(f"Reward per step (rows = agents, color range +/-{lim:.1f}"
                         + (", last step clipped" if succeeded else "") + ")", fontsize=11)
            fig.colorbar(im, ax=ax, label="reward")
            fig.tight_layout()
            fig.savefig(p_rew, dpi=150, bbox_inches="tight")

        # 5. agent_exploration_curves.png
        p_exp = adir / "agent_exploration_curves.png"
        if regenerate or not p_exp.exists() or p_exp.stat().st_mtime < src_mtime:
            import matplotlib.cm as cm
            cum_disc = np.cumsum(disc, axis=0)
            team_new = np.cumsum([int(r["new_free"]) + int(r["new_obstacles"]) for r in traj_rows])
            fig = Figure(figsize=(15.0, 4.3))
            axes = fig.subplots(1, 2)
            plot_per_agent(axes[0], cum_disc, "cells revealed (cumulative)", "Cells revealed per agent")
            ax = axes[1]
            order = np.argsort(-cum_disc[-1])
            small = n_agents <= 16
            colors = [agent_color(int(a)) for a in order] if small else cm.viridis(np.linspace(0, 1, n_agents))
            ax.stackplot(steps_x, cum_disc[:, order].T, colors=colors, alpha=0.85, lw=0,
                         labels=[f"agent {int(a)}" for a in order] if small else ())
            ax.plot(steps_x, team_new, "k--", lw=1.5, label="team total (env)")
            ax.set_xlabel("step")
            ax.set_ylabel("cells revealed (cumulative)")
            ax.set_title("Team discovery stacked by agent" + ("" if small else " (largest contributor at the bottom)"), fontsize=11)
            ax.legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.01, 1.0))
            ax.grid(alpha=0.3)
            fig.tight_layout()
            fig.savefig(p_exp, dpi=150, bbox_inches="tight")

        # 6. contribution_distribution.png
        p_con = adir / "contribution_distribution.png"
        if regenerate or not p_con.exists() or p_con.stat().st_mtime < src_mtime:
            contrib = disc.sum(axis=0)
            n = len(contrib)
            srt = np.sort(contrib)
            gini = float((2 * np.arange(1, n + 1) - n - 1) @ srt / (n * srt.sum())) if srt.sum() > 0 else 0.0
            desc = np.argsort(-contrib)
            fig = Figure(figsize=(13.0, 3.9))
            axes = fig.subplots(1, 2)
            ax = axes[0]
            ax.bar(np.arange(n), contrib[desc], color=[agent_color(int(a)) for a in desc])
            if n <= 16:
                ax.set_xticks(np.arange(n))
                ax.set_xticklabels([f"agent {int(a)}" for a in desc], rotation=45, ha="right", fontsize=8)
            else:
                ax.set_xlabel("agents sorted by contribution")
            ax.axhline(contrib.mean(), color="black", ls="--", lw=1, label=f"mean {contrib.mean():.0f}")
            ax.set_ylabel("cells revealed")
            ax.set_title(f"Discovery per agent, sorted (Gini {gini:.2f})", fontsize=11)
            ax.legend(fontsize=8)
            ax.grid(axis="y", alpha=0.3)
            ax = axes[1]
            x = np.linspace(0, 1, n + 1)
            lorenz = np.concatenate([[0.0], np.cumsum(srt) / max(srt.sum(), 1e-12)])
            ax.plot(x, lorenz, color="tab:blue", lw=2, label="Lorenz curve")
            ax.plot([0, 1], [0, 1], "k--", lw=1, label="perfect equality")
            ax.fill_between(x, lorenz, x, color="tab:blue", alpha=0.15)
            ax.set_xlabel("share of agents (least to most)")
            ax.set_ylabel("share of cells revealed")
            ax.set_title("Lorenz curve of discovery", fontsize=11)
            ax.legend(fontsize=8)
            ax.grid(alpha=0.3)
            fig.tight_layout()
            fig.savefig(p_con, dpi=150, bbox_inches="tight")

    # 7. visit_density_idle.png
    known_path = edir / "known_map_final.npy"
    known = np.load(known_path) if known_path.exists() else None
    H, W = known.shape if known is not None else (int(m.config.get("map_height", 30)), int(m.config.get("map_width", 50)))
    density = np.zeros((H, W))
    np.add.at(density, (pos[:, :, 1].ravel(), pos[:, :, 0].ravel()), 1)
    if moved is not None:
        idle_pct = (moved == 0).mean(axis=0) * 100.0
    else:
        idle_pct = np.all(pos[1:] == pos[:-1], axis=2).mean(axis=0) * 100.0 if len(pos) > 1 else np.zeros(n_agents)
    if len(pos) > 2:
        back = np.all(pos[2:] == pos[:-2], axis=2) & ~np.all(pos[2:] == pos[1:-1], axis=2)
        back_pct = back.mean(axis=0) * 100.0
    else:
        back_pct = np.zeros(n_agents)

    p_vis = adir / "visit_density_idle.png"
    if regenerate or not p_vis.exists() or p_vis.stat().st_mtime < src_mtime:
        from matplotlib.ticker import FuncFormatter
        fig = Figure(figsize=(16.0, 4.9))
        axes = fig.subplots(1, 2, gridspec_kw={"width_ratios": [1.7, 1]})
        ax = axes[0]
        if known is not None:
            bg = np.full((H, W, 3), 0.84)
            bg[known == 1] = 1.0
            bg[known == -1] = 0.1
            ax.imshow(bg, interpolation="nearest")
        vy, vx = np.nonzero(density)
        counts = density[vy, vx]
        norm = Normalize(vmin=1, vmax=max(2.0, float(counts.max()))) if counts.max() <= 10 else LogNorm(vmin=1, vmax=float(counts.max()))
        order_v = np.argsort(counts)
        im = ax.scatter(vx[order_v], vy[order_v], c=counts[order_v], cmap="plasma", norm=norm,
                        s=6 + 14 * np.log1p(counts[order_v]), edgecolors="none")
        ax.set_xlim(-0.5, W - 0.5)
        ax.set_ylim(H - 0.5, -0.5)
        ax.set_aspect("equal")
        cbar = fig.colorbar(im, ax=ax, label="visits (decision ends, all agents)", shrink=0.85)
        if counts.max() <= 10:
            cbar.set_ticks(np.arange(1, int(counts.max()) + 1))
        cbar.ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}"))
        ax.set_title(f"Visit density ({len(pos)} steps, {n_agents} agents)", fontsize=11)
        ax.set_xlabel("x (col)")
        ax.set_ylabel("y (row)")
        ax = axes[1]
        x = np.arange(n_agents)
        if n_agents <= 16:
            w = 0.4
            ax.bar(x - w / 2, idle_pct, w, color="tab:gray", label="idle (did not move)")
            ax.bar(x + w / 2, back_pct, w, color="tab:red", label="back-and-forth (A-B-A)")
            ax.set_xticks(x)
            ax.set_xticklabels([f"agent {a}" for a in x], fontsize=8)
        else:
            order_i = np.argsort(-(idle_pct + back_pct))
            ax.bar(x, idle_pct[order_i], color="tab:gray", label="idle (did not move)")
            ax.bar(x, back_pct[order_i], bottom=idle_pct[order_i], color="tab:red", label="back-and-forth (A-B-A)")
            ax.set_xlabel("agents sorted by idle + back-and-forth")
        ax.set_ylabel("% of steps")
        ax.set_title("Idle and back-and-forth steps per agent", fontsize=11)
        ax.legend(fontsize=8)
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        fig.savefig(p_vis, dpi=150, bbox_inches="tight")

    # 8. status_timeline.png (only when any agent is non-ACTIVE)
    if status is not None and (status != 0).any():
        p_stat = adir / "status_timeline.png"
        if regenerate or not p_stat.exists() or p_stat.stat().st_mtime < src_mtime:
            fig = Figure(figsize=(12.0, max(3.0, 0.12 * n_agents)))
            ax = fig.subplots()
            im = ax.imshow(status.T, aspect="auto", cmap=ListedColormap(["tab:green", "tab:orange", "tab:red"]),
                           norm=BoundaryNorm([-0.5, 0.5, 1.5, 2.5], 3), interpolation="nearest",
                           extent=(steps_x[0] - 0.5, steps_x[-1] + 0.5, n_agents - 0.5, -0.5))
            cbar = fig.colorbar(im, ax=ax, ticks=[0, 1, 2])
            cbar.ax.set_yticklabels(["ACTIVE", "ACTUATOR_FAILED", "SHUTDOWN"])
            ax.set_xlabel("step")
            ax.set_ylabel("agent index")
            agent_yticks(ax)
            ax.set_title("Agent status over the episode", fontsize=11)
            fig.tight_layout()
            fig.savefig(p_stat, dpi=150, bbox_inches="tight")

    # 9. agent_comparison.csv & agent_comparison.md
    p_csv = adir / "agent_comparison.csv"
    if regenerate or not p_csv.exists() or p_csv.stat().st_mtime < src_mtime:
        n_steps = len(traj_rows)
        step_len = np.sqrt((np.diff(pos, axis=0) ** 2).sum(-1)) if len(pos) > 1 else np.zeros((1, n_agents))
        table = []
        for a in range(n_agents):
            partners = [(overlap_matrix[a, b], b) for b in range(n_agents) if b != a]
            top_n, top_b = max(partners) if partners else (0, -1)
            row: Dict[str, Any] = {
                "agent": a, "color": agent_color(a), "unique_cells": len(footprints[a]),
                "path_length": round(float(step_len[:, a].sum()), 1),
                "cells_per_step": round(len(footprints[a]) / max(1, n_steps), 2),
                "overlap_pct": round(float(redundant_pct[a]), 1),
                "top_partner": f"agent{top_b} ({top_n})" if top_n > 0 else "-",
                "mean_nn_dist": round(float(nn_dist[:, a].mean()), 1),
                "near_pct": round(100.0 * float((nn_dist[:, a] < proximity_cells).mean()), 1),
            }
            if has_agent_metrics:
                row["reward_total"] = round(float(reward[:, a].sum()), 2)
                row["discovered"] = round(float(disc[:, a].sum()), 1)
            row["idle_pct"] = round(float(idle_pct[a]), 1)
            row["back_forth_pct"] = round(float(back_pct[a]), 1)
            table.append(row)
        cols = list(table[0])
        with p_csv.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(table)
        md = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        md += ["| " + " | ".join(str(row[c]) for c in cols) + " |" for row in table]
        _atomic_write_text(adir / "agent_comparison.md", "\n".join(md) + "\n")
    return "generated"


def agent_summary_metrics(m: TrainedModel, kind: str = "last", seed: int = 7) -> Dict[str, Any]:
    """Read cached episode summary.json + agents/agent_comparison.csv and compute team Utilitarian & Egalitarian metrics."""
    edir = episode_dir(m, kind, seed)
    adir = agents_dir(m, kind, seed)
    ep_sum = _read_json(edir / "summary.json")
    csv_path = adir / "agent_comparison.csv"
    if not csv_path.exists():
        return {}
    with csv_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return {}
    import numpy as np

    def arr(k):
        return np.array([float(r[k]) for r in rows if r.get(k) not in (None, "")], dtype=float)

    uniq = arr("unique_cells")
    ov = arr("overlap_pct")
    near = arr("near_pct")
    idle = arr("idle_pct")
    back = arr("back_forth_pct")
    disc = arr("discovered")
    rew = arr("reward_total")
    n = len(disc)
    if n > 0 and disc.sum() > 0:
        srt = np.sort(disc)
        gini = float((2 * np.arange(1, n + 1) - n - 1) @ srt / (n * srt.sum()))
        min_over_mean = float(disc.min() / max(1e-9, disc.mean()))
        cv_disc = float(disc.std() / max(1e-9, disc.mean()))
    else:
        gini, min_over_mean, cv_disc = 0.0, 0.0, 0.0
    return {
        "steps": ep_sum.get("steps"),
        "final_coverage": ep_sum.get("final_coverage"),
        "total_collisions": ep_sum.get("total_collisions"),
        "stop_reason": ep_sum.get("stop_reason"),
        "num_agents": len(rows),
        "mean_unique_cells": float(uniq.mean()) if len(uniq) else 0.0,
        "min_unique_cells": float(uniq.min()) if len(uniq) else 0.0,
        "mean_discovered": float(disc.mean()) if len(disc) else 0.0,
        "min_discovered": float(disc.min()) if len(disc) else 0.0,
        "gini_discovery": gini,
        "min_over_mean_discovery": min_over_mean,
        "cv_discovery": cv_disc,
        "mean_overlap_pct": float(ov.mean()) if len(ov) else 0.0,
        "mean_near_pct": float(near.mean()) if len(near) else 0.0,
        "mean_idle_pct": float(idle.mean()) if len(idle) else 0.0,
        "mean_back_forth_pct": float(back.mean()) if len(back) else 0.0,
        "mean_reward_total": float(rew.mean()) if len(rew) else 0.0,
        "has_status_timeline": (adir / "status_timeline.png").exists(),
    }


def _stitch_png_row(sources: Sequence[Tuple[Path, str]], out_path: Path, suptitle: str,
                    figsize: Tuple[float, float] = (18.0, 3.6), regenerate: bool = False) -> Tuple[Optional[Path], str]:
    """Place existing individual PNGs side by side in a 1xN horizontal strip, reusing out_path when up-to-date."""
    existing = [(p, title) for p, title in sources if p.exists()]
    if not existing:
        return None, "missing_source"
    newest = max(p.stat().st_mtime for p, _ in existing)
    if not regenerate and out_path.exists() and out_path.stat().st_mtime >= newest:
        return out_path, "reused"
    from matplotlib.figure import Figure
    import matplotlib.image as mpimg
    import numpy as np
    fig = Figure(figsize=figsize)
    axes = np.atleast_1d(fig.subplots(1, len(existing)))
    for ax, (img_path, title) in zip(axes, existing):
        ax.imshow(mpimg.imread(str(img_path)))
        if title:
            ax.set_title(title, fontsize=9.5)
        ax.axis("off")
    if suptitle:
        fig.suptitle(suptitle, fontsize=10)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=115, bbox_inches="tight")
    return out_path, "composed"


def _stitch_pair(sources: Sequence[Tuple[Path, str]], out_path: Path, regenerate: bool = False) -> Tuple[Optional[Path], str]:
    """Two existing PNGs side by side (1x2), reusing out_path when it is newer than both sources."""
    existing = [(p, t) for p, t in sources if p.exists()]
    if not existing:
        return None, "missing_source"
    newest = max(p.stat().st_mtime for p, _ in existing)
    if not regenerate and out_path.exists() and out_path.stat().st_mtime >= newest:
        return out_path, "reused"
    from matplotlib.figure import Figure
    import matplotlib.image as mpimg
    import numpy as np
    fig = Figure(figsize=(13.0, 4.4))
    axes = np.atleast_1d(fig.subplots(1, len(existing)))
    for ax, (img_path, title) in zip(axes, existing):
        ax.imshow(mpimg.imread(str(img_path)))
        ax.set_title(title, fontsize=11)
        ax.axis("off")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=115, bbox_inches="tight")
    return out_path, "composed"


def compose_training_rows(m: TrainedModel, regenerate: bool = False) -> Tuple[Dict[str, Path], str]:
    """Compose the five 1x2 training pairs (PAIR_SPECS) from outputs/<key>/training/*.png. Returns ({name: path}, status)."""
    ensure_training_plots(m, regenerate=regenerate)
    tdir = training_dir(m)
    made: Dict[str, Path] = {}
    states = []
    for name, ((f1, t1), (f2, t2)) in PAIR_SPECS.items():
        p, st = _stitch_pair([(tdir / f1, t1), (tdir / f2, t2)], pair_path(m, name), regenerate=regenerate)
        states.append(st)
        if p is not None:
            made[name] = p
    status = "reused" if states and all(s == "reused" for s in states) else ("composed" if made else "missing_source")
    return made, status


def compose_episode_agents_row(m: TrainedModel, kind: str = "last", seed: int = 7,
                               regenerate: bool = False) -> Tuple[Optional[Path], str]:
    """Compose episode coverage curve + episode reward curve (1x2); the agents_<kind>/ PNGs are shown one by one as they are."""
    ensure_agent_artifacts(m, kind=kind, seed=seed, regenerate=regenerate)
    edir = episode_dir(m, kind, seed)
    if not edir.exists() or not agents_dir(m, kind, seed).exists():
        return None, "missing_replay"
    return _stitch_pair([(edir / "coverage_curve.png", "Episode Coverage Curve"),
                         (edir / "reward_curve.png", "Episode Reward Curve")], episode_pair_path(m, kind, seed), regenerate=regenerate)


def _sync_model_figures_to_assets(m: TrainedModel, kind: str = "last", seed: int = 7) -> None:
    """Copy a model's card PNGs into git-tracked assets/figure/04_benchmark_models/<key>/ so GitHub renders them."""
    import shutil
    froot = ROOT / "assets" / "figure" / "04_benchmark_models" / m.key
    b_dst = froot / "benchmark"
    b_dst.mkdir(parents=True, exist_ok=True)
    for name in PAIR_SPECS:
        p = pair_path(m, name)
        if p.exists():
            dst = b_dst / p.name
            if not dst.exists() or dst.stat().st_mtime < p.stat().st_mtime:
                shutil.copy2(p, dst)
    if kind in m.checkpoints:
        for p in (snapshot_path(m, kind, seed), episode_pair_path(m, kind, seed)):
            if p.exists():
                dst = b_dst / p.name
                if not dst.exists() or dst.stat().st_mtime < p.stat().st_mtime:
                    shutil.copy2(p, dst)
        adir = agents_dir(m, kind, seed)
        a_dst = froot / f"agents_{kind}"
        a_dst.mkdir(parents=True, exist_ok=True)
        for fn in AGENT_SINGLE_PNGS:
            p = adir / fn
            if p.exists():
                dst = a_dst / fn
                if not dst.exists() or dst.stat().st_mtime < p.stat().st_mtime:
                    shutil.copy2(p, dst)


def ensure_model_visuals(m: TrainedModel, kind: str = "last", seed: int = 7,
                         make_missing_replay: bool = False, regenerate: bool = False) -> Dict[str, str]:
    """Ensure all reusable visual artifacts for model ``m`` exist:
    1) outputs/<key>/training/* + pair_progress_a/b.png & pair_ppo_a/b/c.png (1x2 each)
    2) outputs/<key>/episode_<kind>/* + snapshot_<kind>_s<seed>.png
    3) outputs/<key>/agents_<kind>/* + pair_episode_<kind>_s<seed>.png"""
    res: Dict[str, str] = {}
    res["training_plots"] = ensure_training_plots(m, regenerate=regenerate)
    _, res["training_rows"] = compose_training_rows(m, regenerate=regenerate)
    if kind not in m.checkpoints:
        res["snapshot"] = "no_checkpoint"
        res["agent_plots"] = "no_checkpoint"
        res["episode_agents_row"] = "no_checkpoint"
        _sync_model_figures_to_assets(m, kind=kind, seed=seed)
        return res
    edir = episode_dir(m, kind, seed)
    if not (edir / "final_map.png").exists():
        if make_missing_replay:
            render_episode(m, kind, seed, dry_run=False)
            res["replay"] = "replayed"
        else:
            res["replay"] = "missing"
            res["snapshot"] = "missing"
            res["agent_plots"] = "missing"
            res["episode_agents_row"] = "missing"
            _sync_model_figures_to_assets(m, kind=kind, seed=seed)
            return res
    else:
        res["replay"] = "reused"
    snap = snapshot_path(m, kind, seed)
    before = snap.stat().st_mtime if snap.exists() else None
    compose_snapshot(m, kind, seed)
    after = snap.stat().st_mtime if snap.exists() else None
    res["snapshot"] = "reused" if (before is not None and before == after) else ("composed" if after is not None else "missing")
    res["agent_plots"] = ensure_agent_artifacts(m, kind=kind, seed=seed, regenerate=regenerate)
    _, res["episode_agents_row"] = compose_episode_agents_row(m, kind=kind, seed=seed, regenerate=regenerate)
    _sync_model_figures_to_assets(m, kind=kind, seed=seed)
    return res


# ------------------------------------------------------------------ cross-model & literature-backed benchmark visuals
def _smooth_1d(y, w: int):
    import numpy as np
    arr = np.asarray(y, dtype=float)
    if w <= 1 or len(arr) < 2:
        return arr
    w = min(w, len(arr))
    kernel = np.ones(w, dtype=float)
    num = np.convolve(np.where(np.isnan(arr), 0.0, arr), kernel, mode="same")
    den = np.convolve((~np.isnan(arr)).astype(float), kernel, mode="same")
    return np.where(den > 0, num / np.maximum(den, 1e-9), np.nan)


def plot_all_groups_eval_curves(models: Sequence[TrainedModel], out_path: Path, smooth: int = 3,
                                regenerate: bool = False) -> Path:
    """Plot training-time evaluation curves (coverage, steps, collisions) across all 4 model groups in a 4x3 panel."""
    src_mtimes = [ (m.run_dir / "metrics.csv").stat().st_mtime for m in models if (m.run_dir / "metrics.csv").exists() ]
    if not regenerate and out_path.exists() and src_mtimes and out_path.stat().st_mtime >= max(src_mtimes):
        return out_path
    import numpy as np
    import matplotlib.cm as cm
    from matplotlib.figure import Figure

    groups = sorted({m.group for m in models}, key=lambda g: (int(g.split("agents")[0]), g))
    fig = Figure(figsize=(17.5, 3.6 * len(groups)))
    axes = np.atleast_2d(fig.subplots(len(groups), 3))
    metrics = (
        ("coverage", "eval coverage"),
        ("steps", "eval steps (cap 120)"),
        ("collisions", "eval collisions / episode"),
    )
    for g_idx, g in enumerate(groups):
        gms = [m for m in models if m.group == g and m.series.get("update") and m.training.get("eval_points")]
        if g == "4agents_1x1_map" and len(gms) > 8:
            # Group Stage 1a by condition and plot per-condition mean curve + faint individual seed lines
            conds = sorted({m.condition for m in gms})
            colors = cm.tab10(np.arange(len(conds)) % 10)
            for c_idx, cond in enumerate(conds):
                cms = [m for m in gms if m.condition == cond]
                col = colors[c_idx]
                all_u = sorted({u for m in cms for u in m.series.get("update", [])})
                for m in cms:
                    u = np.asarray(m.series["update"], dtype=float)
                    for m_idx, (k, _) in enumerate(metrics):
                        y = _smooth_1d(m.series.get(k, []), smooth)
                        axes[g_idx, m_idx].plot(u, y, color=col, lw=0.7, alpha=0.28)
                for m_idx, (k, _) in enumerate(metrics):
                    mean_y = []
                    for u_val in all_u:
                        vals = [m.series[k][m.series["update"].index(u_val)] for m in cms if u_val in m.series.get("update", [])]
                        mean_y.append(float(np.mean(vals)) if vals else np.nan)
                    axes[g_idx, m_idx].plot(all_u, _smooth_1d(mean_y, smooth), color=col, lw=2.0,
                                            label=f"{cond} (n={len(cms)})")
        else:
            colors = cm.tab10(np.arange(max(1, len(gms))) % 10)
            for idx, m in enumerate(gms):
                u = np.asarray(m.series["update"], dtype=float)
                label = f"{m.short} ({m.run_dir.name[-6:]})" if sum(x.short == m.short for x in gms) > 1 else m.short
                for m_idx, (k, _) in enumerate(metrics):
                    y = _smooth_1d(m.series.get(k, []), smooth)
                    axes[g_idx, m_idx].plot(u, y, color=colors[idx], lw=1.8, label=label)
        for m_idx, (k, ylabel) in enumerate(metrics):
            ax = axes[g_idx, m_idx]
            if k == "coverage":
                ax.axhline(0.95, color="gray", linestyle=":", lw=1.0)
            ax.set_xlabel("update")
            ax.set_ylabel(ylabel)
            ax.set_title(f"{g} — {ylabel}", fontsize=9.5)
            ax.grid(alpha=0.3)
        axes[g_idx, 0].legend(fontsize=7.5, ncol=2 if len(gms) > 5 else 1, loc="lower right")
    fig.suptitle("Training-Time Evaluation Curves Across All 4 Model Groups (Own Training Condition)", fontsize=11)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=140, bbox_inches="tight")
    return out_path


def plot_ppo_diagnostics_by_group(models: Sequence[TrainedModel], out_path: Path, group: Optional[str] = None,
                                  smooth: int = 9, regenerate: bool = False) -> Path:
    """Plot training-mode PPO internal diagnostics (Train Coverage, Policy Entropy, Value Loss, Approx KL)."""
    src_mtimes = [(m.run_dir / "metrics.csv").stat().st_mtime for m in models if (m.run_dir / "metrics.csv").exists()]
    if not regenerate and out_path.exists() and src_mtimes and out_path.stat().st_mtime >= max(src_mtimes):
        return out_path
    import numpy as np
    import matplotlib.cm as cm
    from matplotlib.figure import Figure

    groups = [group] if group else sorted({m.group for m in models}, key=lambda g: (int(g.split("agents")[0]), g))
    fig = Figure(figsize=(18.5, 3.5 * len(groups)))
    axes = np.atleast_2d(fig.subplots(len(groups), 4))
    specs = (
        ("coverage", "train coverage", False),
        ("entropy", "policy entropy", False),
        ("value_loss", "value loss (log scale)", True),
        ("approx_kl", "approx KL divergence", False),
    )
    for g_idx, g in enumerate(groups):
        gms = [m for m in models if m.group == g and (m.run_dir / "metrics.csv").exists()]
        if g == "4agents_1x1_map" and len(gms) > 8:
            conds = sorted({m.condition for m in gms})
            colors = cm.tab10(np.arange(len(conds)) % 10)
            for c_idx, cond in enumerate(conds):
                cms = [m for m in gms if m.condition == cond]
                ts_list = [train_series(m.run_dir) for m in cms]
                ts_list = [ts for ts in ts_list if ts.get("update")]
                if not ts_list:
                    continue
                max_len = max(len(ts["update"]) for ts in ts_list)
                u_ref = max(ts_list, key=lambda ts: len(ts["update"]))["update"]
                for s_idx, (k, _, _) in enumerate(specs):
                    mat = np.full((len(ts_list), max_len), np.nan)
                    for r_i, ts in enumerate(ts_list):
                        arr = np.asarray(ts.get(k, []), dtype=float)
                        mat[r_i, :len(arr)] = arr
                    mean_y = np.nanmean(mat, axis=0)
                    axes[g_idx, s_idx].plot(u_ref, _smooth_1d(mean_y, smooth), color=colors[c_idx], lw=1.8,
                                            label=f"{cond} (n={len(ts_list)})")
        else:
            colors = cm.tab10(np.arange(max(1, len(gms))) % 10)
            for idx, m in enumerate(gms):
                ts = train_series(m.run_dir)
                if not ts.get("update"):
                    continue
                u = np.asarray(ts["update"], dtype=float)
                label = f"{m.short} ({m.run_dir.name[-6:]})" if sum(x.short == m.short for x in gms) > 1 else m.short
                for s_idx, (k, _, _) in enumerate(specs):
                    y = _smooth_1d(ts.get(k, []), smooth)
                    axes[g_idx, s_idx].plot(u[:len(y)], y, color=colors[idx], lw=1.6, label=label)
        for s_idx, (k, ylabel, is_log) in enumerate(specs):
            ax = axes[g_idx, s_idx]
            if k == "coverage":
                ax.axhline(0.95, color="gray", ls=":", lw=1.0)
            if is_log:
                ax.set_yscale("log")
            ax.set_xlabel("update")
            ax.set_ylabel(ylabel)
            ax.set_title(f"{g} — {ylabel}", fontsize=9.5)
            ax.grid(alpha=0.3)
        axes[g_idx, 0].legend(fontsize=7, ncol=2 if len(gms) > 5 else 1, loc="best")
    fig.suptitle("Training-Mode PPO Diagnostics Across Model Groups (Coverage, Entropy, Value Loss, Approx KL)", fontsize=11)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=140, bbox_inches="tight")
    return out_path


def plot_sample_efficiency_vs_final(models: Sequence[TrainedModel], out_path: Path, regenerate: bool = False) -> Path:
    """Yu et al. (NeurIPS 2022) dual reporting: Sample efficiency (first update reaching 0.95 coverage) vs final performance."""
    src_mtimes = [(m.run_dir / "metrics.csv").stat().st_mtime for m in models if (m.run_dir / "metrics.csv").exists()]
    if not regenerate and out_path.exists() and src_mtimes and out_path.stat().st_mtime >= max(src_mtimes):
        return out_path
    import numpy as np
    from matplotlib.figure import Figure

    fig = Figure(figsize=(15.5, 5.2))
    axes = fig.subplots(1, 2)
    group_palette = {
        "4agents_1x1_map": ("tab:blue", "o"),
        "4agents_5x5_local": ("tab:purple", "s"),
        "16agents_5x5_local": ("tab:orange", "^"),
        "64agents_5x5_local": ("tab:green", "D"),
    }
    nr_x = 2250.0  # dedicated x-coordinate for runs that never reached 0.95 within 2000 updates
    for g, (col, marker) in group_palette.items():
        gms = [m for m in models if m.group == g and m.training.get("eval_points")]
        if not gms:
            continue
        xs, covs, steps, colls, labels = [], [], [], [], []
        for idx, m in enumerate(gms):
            t = m.training
            hit = t.get("first_update_at_target")
            jitter = ((idx % 5) - 2) * 14.0 if hit is not None else ((idx % 4) - 1.5) * 25.0
            xs.append((float(hit) if hit is not None else nr_x) + jitter)
            covs.append(float(t.get("last5_coverage", np.nan)))
            steps.append(float(t.get("last5_steps", np.nan)))
            colls.append(float(t.get("last5_collisions", 0.0)))
            labels.append(m.short)
        sizes = [max(45.0, min(220.0, 260.0 - 1.6 * s)) for s in steps]
        axes[0].scatter(xs, covs, c=col, marker=marker, s=sizes, alpha=0.82, edgecolors="black", linewidths=0.5, label=g)
        axes[1].scatter(xs, steps, c=col, marker=marker, s=[45.0 + min(200.0, c * 0.45) for c in colls],
                        alpha=0.82, edgecolors="black", linewidths=0.5, label=g)
        for idx_pt, (x_v, c_v, s_v, lab, m_obj) in enumerate(zip(xs, covs, steps, labels, gms)):
            if g != "4agents_1x1_map" or m_obj.condition in ("base", "pilot_C0") or m_obj.status != "done":
                offsets = [(5, 4), (5, -9), (-48, 6), (-48, -9), (6, 10), (6, -13)]
                ox, oy = offsets[idx_pt % len(offsets)]
                axes[0].annotate(lab, (x_v, c_v), xytext=(ox, oy), textcoords="offset points", fontsize=7.2)
                axes[1].annotate(lab, (x_v, s_v), xytext=(ox, oy), textcoords="offset points", fontsize=7.2)

    for ax in axes:
        ax.axvline(2050, color="crimson", ls="--", lw=1.0, alpha=0.6)
        ax.set_xlim(-80, 2480)
        xticks = [25, 400, 800, 1200, 1600, 2000, int(nr_x)]
        ax.set_xticks(xticks)
        ax.set_xticklabels(["25", "400", "800", "1200", "1600", "2000", "NR\n(>2000)"])
        ax.set_xlabel("Sample efficiency: first update reaching 0.95 coverage (NR = not reached)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8, loc="best")
    axes[0].axhline(0.95, color="gray", ls=":", lw=1.0)
    axes[0].set_ylabel("Final eval coverage (last 5 eval mean)")
    axes[0].set_title("Sample Efficiency vs. Final Eval Coverage\n(marker size = faster completion steps)", fontsize=10)
    axes[1].set_ylabel("Final eval steps (last 5 eval mean, cap 120)")
    axes[1].set_title("Sample Efficiency vs. Final Eval Steps\n(marker size = eval collisions / episode)", fontsize=10)
    fig.suptitle("Dual Reporting of Sample Efficiency and Convergence Performance Across All 33 Runs (Yu et al., NeurIPS 2022)", fontsize=11)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=145, bbox_inches="tight")
    return out_path


def plot_agent_fairness_egalitarian(models: Sequence[TrainedModel], out_path: Path, kind: str = "last",
                                    seed: int = 7, regenerate: bool = False) -> Path:
    """Huh & Mohapatra (2023) Utilitarian vs Egalitarian workload distribution & spatial redundancy across 31 models."""
    if not regenerate and out_path.exists():
        return out_path
    import numpy as np
    from matplotlib.figure import Figure

    items = []
    for m in models:
        if kind not in m.checkpoints:
            continue
        ensure_agent_artifacts(m, kind=kind, seed=seed, regenerate=False)
        meta = agent_summary_metrics(m, kind=kind, seed=seed)
        if meta:
            items.append((m, meta))
    fig = Figure(figsize=(18.0, 5.4))
    axes = fig.subplots(1, 3, gridspec_kw={"width_ratios": [1.0, 1.0, 1.35]})
    group_palette = {
        "4agents_1x1_map": ("tab:blue", "o"),
        "4agents_5x5_local": ("tab:purple", "s"),
        "16agents_5x5_local": ("tab:orange", "^"),
        "64agents_5x5_local": ("tab:green", "D"),
    }
    for g, (col, marker) in group_palette.items():
        sub = [(m, meta) for m, meta in items if m.group == g]
        if not sub:
            continue
        ginis = [meta["gini_discovery"] for _, meta in sub]
        min_ratios = [meta["min_over_mean_discovery"] for _, meta in sub]
        overlaps = [meta["mean_overlap_pct"] for _, meta in sub]
        ineffs = [meta["mean_idle_pct"] + meta["mean_back_forth_pct"] for _, meta in sub]
        sizes = [60.0 + 110.0 * float(meta.get("final_coverage") or 0.5) for _, meta in sub]
        axes[0].scatter(ginis, min_ratios, c=col, marker=marker, s=sizes, alpha=0.82, edgecolors="black", lw=0.5, label=g)
        axes[1].scatter(overlaps, ineffs, c=col, marker=marker, s=sizes, alpha=0.82, edgecolors="black", lw=0.5, label=g)
        for m, meta in sub:
            if g != "4agents_1x1_map":
                axes[0].annotate(m.short, (meta["gini_discovery"], meta["min_over_mean_discovery"]),
                                 xytext=(4, 2), textcoords="offset points", fontsize=7.5)
                axes[1].annotate(m.short, (meta["mean_overlap_pct"], meta["mean_idle_pct"] + meta["mean_back_forth_pct"]),
                                 xytext=(4, 2), textcoords="offset points", fontsize=7.5)

    axes[0].set_xlabel("Discovery Gini coefficient (0 = perfect equality)")
    axes[0].set_ylabel("Worst-agent discovery ratio: min(disc) / mean(disc)")
    axes[0].set_title("Egalitarian Fairness: Gini vs. Worst-Agent Share\n(upper-left = balanced team contribution)", fontsize=9.5)
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=7.5, loc="best")

    axes[1].set_xlabel("Mean pairwise path overlap within radius 2 (%)")
    axes[1].set_ylabel("Mean idle + back-and-forth (A-B-A) steps (%)")
    axes[1].set_title("Spatial Redundancy vs. Motion Inefficiency\n(lower-left = minimal overlap & dithering)", fontsize=9.5)
    axes[1].grid(alpha=0.3)

    # Panel 3: Key models & Stage 1a group summary horizontal bars
    focus = [(m.short if sum(x.short == m.short for x, _ in items) == 1 else f"{m.short} ({m.run_dir.name[-6:]})", meta)
             for m, meta in items if m.group != "4agents_1x1_map"]
    s1a = [meta for m, meta in items if m.group == "4agents_1x1_map"]
    if s1a:
        focus.insert(0, ("4a 1x1 Stage1a (mean n=19)", {
            "gini_discovery": float(np.mean([x["gini_discovery"] for x in s1a])),
            "min_over_mean_discovery": float(np.mean([x["min_over_mean_discovery"] for x in s1a])),
            "mean_overlap_pct": float(np.mean([x["mean_overlap_pct"] for x in s1a])),
            "mean_idle_pct": float(np.mean([x["mean_idle_pct"] for x in s1a])),
            "mean_back_forth_pct": float(np.mean([x["mean_back_forth_pct"] for x in s1a])),
        }))
    y = np.arange(len(focus))
    h = 0.26
    ax = axes[2]
    ax.barh(y - h, [x[1]["gini_discovery"] * 100.0 for x in focus], height=h, color="tab:blue", label="Discovery Gini x100")
    ax.barh(y, [x[1]["mean_overlap_pct"] for x in focus], height=h, color="tab:orange", label="Path overlap (%)")
    ax.barh(y + h, [x[1]["mean_idle_pct"] + x[1]["mean_back_forth_pct"] for x in focus], height=h, color="tab:red",
            label="Idle + back-and-forth (%)")
    ax.set_yticks(y)
    ax.set_yticklabels([x[0] for x in focus], fontsize=7.5)
    ax.invert_yaxis()
    ax.set_xlabel("Percentage / Scaled Index")
    ax.set_title("Per-Agent Workload Inequality, Overlap & Dithering\n(Replay Episode Diagnostics)", fontsize=9.5)
    ax.legend(fontsize=7.5, loc="lower right")
    ax.grid(axis="x", alpha=0.3)

    fig.suptitle(f"Utilitarian vs. Egalitarian Multi-Agent Workload & Spatial Efficiency ({kind} checkpoint, seed {seed})", fontsize=11)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=145, bbox_inches="tight")
    return out_path


def plot_pareto_and_efficiency(models: Sequence[TrainedModel], records: Sequence[Dict[str, Any]],
                               suites: Sequence[Suite], out_path: Path, kinds: Sequence[str] = ("best", "last"),
                               regenerate: bool = False) -> Path:
    """LaCAM (AAAI 2023) & MAPF (2025): Speed (steps) vs Safety (collisions/step) Pareto frontier & Travel Efficiency."""
    if not regenerate and out_path.exists():
        return out_path
    import numpy as np
    import matplotlib.cm as cm
    from matplotlib.figure import Figure

    active_suites = [s for s in suites if suite_records(records, s, models)]
    if not active_suites:
        return out_path
    by_key = {m.key: m for m in models}
    fig = Figure(figsize=(5.8 * len(active_suites), 8.6))
    axes = np.atleast_2d(fig.subplots(2, len(active_suites)))
    if len(active_suites) == 1:
        axes = axes.reshape(2, 1)

    for s_idx, suite in enumerate(active_suites):
        sr = suite_records(records, suite, models)
        rows = [(m.key, k) for m in models if m.group == suite.group for k in kinds
                if any(r["model"] == m.key and r["kind"] == k for r in sr)]
        model_keys = sorted({m for m, _ in rows}, key=lambda k_: by_key[k_].started_at)
        cmap = cm.tab10(np.arange(max(1, len(model_keys))) % 10)
        color_of = {mk: cmap[i] for i, mk in enumerate(model_keys)}

        pts = []
        for m_key, k in rows:
            rs = [r for r in sr if r["model"] == m_key and r["kind"] == k]
            if not rs:
                continue
            succ_rate = sum(r["success"] for r in rs) / len(rs)
            mean_steps = float(np.mean([r["steps"] for r in rs]))
            coll_per_step = sum(r["collisions"] for r in rs) / max(1, sum(r["steps"] for r in rs))
            trav_eff = sum(r.get("travel_cells", 0) for r in rs) / max(1, sum(r.get("explored_free", 0) for r in rs))
            pts.append({
                "m": m_key, "k": k, "label": f"{by_key[m_key].short} ({k})",
                "succ": succ_rate, "steps": mean_steps, "coll_step": coll_per_step, "travel": trav_eff,
            })

        ax_top = axes[0, s_idx]
        ax_bot = axes[1, s_idx]
        flat_sr = (max(p["succ"] for p in pts) - min(p["succ"] for p in pts)) < 0.05 if pts else False
        for idx_p, p in enumerate(pts):
            col = color_of[p["m"]]
            mk = "o" if p["k"] == "last" else "^"
            sz = 55.0 + 150.0 * p["succ"]
            offsets = [(4, 3), (4, -8), (-42, 4), (-42, -8)]
            ox, oy = offsets[idx_p % len(offsets)]
            ax_top.scatter(p["steps"], p["coll_step"], c=[col], marker=mk, s=sz, alpha=0.85,
                           edgecolors="black", lw=0.6, label=p["label"])
            ax_top.annotate(f"{by_key[p['m']].condition} s{by_key[p['m']].seed} ({p['k'][0]})",
                            (p["steps"], p["coll_step"]), xytext=(ox, oy), textcoords="offset points", fontsize=7.3)
            y_bot = p["steps"] if flat_sr else p["succ"] * 100.0
            ax_bot.scatter(p["travel"], y_bot, c=[col], marker=mk, s=90.0, alpha=0.85,
                           edgecolors="black", lw=0.6, label=p["label"])
            ax_bot.annotate(f"{by_key[p['m']].condition} s{by_key[p['m']].seed} ({p['k'][0]})",
                            (p["travel"], y_bot), xytext=(ox, oy), textcoords="offset points", fontsize=7.3)

        # Compute 2D Pareto frontier on (steps, coll_step) among points with at least median success rate
        if pts:
            min_succ = max(0.5, float(np.median([p["succ"] for p in pts])))
            cand = sorted([p for p in pts if p["succ"] >= min_succ], key=lambda x: (x["steps"], x["coll_step"]))
            pareto = []
            best_y = float("inf")
            for p in cand:
                if p["coll_step"] <= best_y:
                    pareto.append(p)
                    best_y = p["coll_step"]
            if len(pareto) >= 2:
                ax_top.plot([p["steps"] for p in pareto], [p["coll_step"] for p in pareto],
                            "r--", lw=1.4, alpha=0.75, label="Pareto frontier (speed vs safety)")

        ax_top.set_xlabel("Mean episode steps across suite conditions (lower = faster)")
        ax_top.set_ylabel("Collisions per step (total collisions / total steps)")
        ax_top.set_title(f"{suite.name} ({suite.agents}a {suite.map_tiles}) — Speed vs. Safety Pareto\n"
                         f"(size = success rate, o=last, ^=best)", fontsize=9.5)
        ax_top.grid(alpha=0.3)

        ax_bot.set_xlabel("Travelled cells / explored free cells (lower = higher path efficiency)")
        if flat_sr:
            ax_bot.set_ylabel("Mean episode steps (all models = 100% SR)")
            ax_bot.set_title(f"{suite.name} — Path Economy vs. Completion Speed (100% SR)", fontsize=9.5)
        else:
            ax_bot.set_ylabel("Suite mean success rate (%)")
            ax_bot.set_ylim(-5, 105)
            ax_bot.set_title(f"{suite.name} — Path Economy vs. Success Rate", fontsize=9.5)
        ax_bot.grid(alpha=0.3)

    fig.suptitle("Multi-Objective Pareto Frontier (Makespan vs. Collision Rate) & Normalized Travel Efficiency", fontsize=11)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=145, bbox_inches="tight")
    return out_path


def plot_degradation_regret(models: Sequence[TrainedModel], records: Sequence[Dict[str, Any]],
                            suites: Sequence[Suite], out_path: Path, kinds: Sequence[str] = ("best", "last"),
                            regenerate: bool = False) -> Path:
    """Huh & Mohapatra (2023): Condition generalization & Degradation Regret from nominal condition to fault/comm stress."""
    if not regenerate and out_path.exists():
        return out_path
    import numpy as np
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    active_suites = [s for s in suites if suite_records(records, s, models) and len(s.conditions) > 1]
    if not active_suites:
        return out_path
    by_key = {m.key: m for m in models}
    fig = Figure(figsize=(5.8 * len(active_suites), 8.8))
    axes = np.atleast_2d(fig.subplots(2, len(active_suites)))
    if len(active_suites) == 1:
        axes = axes.reshape(2, 1)

    # Map model condition name to its matched stressed evaluation condition (for highlighting in-distribution cells)
    specialist_map = {
        "actuator": "A",
        "wear": "W",
        "actuatorhazard": "AH",
        "meshlos": "LOS30",
        "shutdown5e3": "S",
    }

    for s_idx, suite in enumerate(active_suites):
        sr = suite_records(records, suite, models)
        conds = list(suite.conditions)
        nom = "none" if "none" in conds else ("ideal" if "ideal" in conds else conds[0])
        stressed = [c for c in conds if c != nom]
        rows = [(m.key, k) for m in models if m.group == suite.group for k in kinds
                if any(r["model"] == m.key and r["kind"] == k for r in sr)]
        mat = matrix(sr, rows, conds)

        d_steps_mat = np.full((len(rows), len(stressed)), np.nan)
        d_succ_mat = np.full((len(rows), len(stressed)), np.nan)
        d_coll_mat = np.full((len(rows), len(stressed)), np.nan)

        for i, (m_key, k) in enumerate(rows):
            nom_steps = {r["seed"]: r["steps"] for r in sr if r["model"] == m_key and r["kind"] == k and r["condition"] == nom}
            nom_coll = {r["seed"]: r["collisions"] for r in sr if r["model"] == m_key and r["kind"] == k and r["condition"] == nom}
            nom_sr = mat.get((m_key, k, nom), {}).get("success_rate", np.nan)
            for j, c in enumerate(stressed):
                st = mat.get((m_key, k, c), {})
                if st:
                    d_succ_mat[i, j] = (st.get("success_rate", np.nan) - nom_sr) * 100.0
                diffs_s = [r["steps"] - nom_steps[r["seed"]] for r in sr
                           if r["model"] == m_key and r["kind"] == k and r["condition"] == c and r["seed"] in nom_steps]
                diffs_c = [r["collisions"] - nom_coll[r["seed"]] for r in sr
                           if r["model"] == m_key and r["kind"] == k and r["condition"] == c and r["seed"] in nom_coll]
                if diffs_s:
                    d_steps_mat[i, j] = float(np.median(diffs_s))
                if diffs_c:
                    d_coll_mat[i, j] = float(np.median(diffs_c))

        ylabels = [f"{by_key[m].short} {k}" for m, k in rows]
        ax1 = axes[0, s_idx]
        vmax_s = max(5.0, float(np.nanmax(np.abs(d_steps_mat))) if not np.all(np.isnan(d_steps_mat)) else 5.0)
        im1 = ax1.imshow(d_steps_mat, cmap="YlOrRd", vmin=min(0.0, float(np.nanmin(d_steps_mat))), vmax=vmax_s, aspect="auto")
        ax1.set_xticks(range(len(stressed)))
        ax1.set_xticklabels([f"{nom} -> {c}" for c in stressed], fontsize=8.5)
        ax1.set_yticks(range(len(rows)))
        ax1.set_yticklabels(ylabels, fontsize=8)
        for i, (m_key, _) in enumerate(rows):
            target_c = specialist_map.get(by_key[m_key].condition)
            for j, c in enumerate(stressed):
                val_s = d_steps_mat[i, j]
                val_sr = d_succ_mat[i, j]
                if not np.isnan(val_s):
                    txt = f"{val_s:+.1f} st\n({val_sr:+.0f}%p SR)"
                    r_, g_, b_, _ = im1.cmap(im1.norm(val_s))
                    ax1.text(j, i, txt, ha="center", va="center", fontsize=7.5,
                             color="black" if 0.299 * r_ + 0.587 * g_ + 0.114 * b_ > 0.5 else "white")
                if c == target_c:
                    ax1.add_patch(Rectangle((j - 0.48, i - 0.48), 0.96, 0.96, fill=False, edgecolor="blue", lw=2.0))
        ax1.set_title(f"{suite.name}: Step Slowdown & SR Regret vs '{nom}'\n(blue box = model's own training fault/comm)", fontsize=9.5)
        fig.colorbar(im1, ax=ax1, fraction=0.04, label="median dSteps vs nominal")

        ax2 = axes[1, s_idx]
        vmax_c = max(10.0, float(np.nanmax(np.abs(d_coll_mat))) if not np.all(np.isnan(d_coll_mat)) else 10.0)
        im2 = ax2.imshow(d_coll_mat, cmap="PuOr_r", vmin=-vmax_c * 0.4, vmax=vmax_c, aspect="auto")
        ax2.set_xticks(range(len(stressed)))
        ax2.set_xticklabels([f"{nom} -> {c}" for c in stressed], fontsize=8.5)
        ax2.set_yticks(range(len(rows)))
        ax2.set_yticklabels(ylabels, fontsize=8)
        for i, (m_key, _) in enumerate(rows):
            target_c = specialist_map.get(by_key[m_key].condition)
            for j, c in enumerate(stressed):
                val_c = d_coll_mat[i, j]
                if not np.isnan(val_c):
                    r_, g_, b_, _ = im2.cmap(im2.norm(val_c))
                    ax2.text(j, i, f"{val_c:+.1f} coll", ha="center", va="center", fontsize=7.5,
                             color="black" if 0.299 * r_ + 0.587 * g_ + 0.114 * b_ > 0.5 else "white")
                if c == target_c:
                    ax2.add_patch(Rectangle((j - 0.48, i - 0.48), 0.96, 0.96, fill=False, edgecolor="blue", lw=2.0))
        ax2.set_title(f"{suite.name}: Median Collision Regret vs '{nom}'", fontsize=9.5)
        fig.colorbar(im2, ax=ax2, fraction=0.04, label="median dCollisions vs nominal")

    fig.suptitle("Degradation Regret Matrix Under Fault & Communication Stress (Seed-Paired vs. Nominal Condition)", fontsize=11)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=145, bbox_inches="tight")
    return out_path


def plot_trackA_all33_dashboard(models: Sequence[TrainedModel], out_path: Path, stage1a_out_path: Path,
                                kind: str = "last", seed: int = 7, regenerate: bool = False) -> List[Dict[str, Any]]:
    """Section 7 Track A: Visual comparison across ALL 33 catalogued runs + Stage 1a seed-aggregated comparison."""
    import numpy as np
    from matplotlib.figure import Figure

    rows: List[Dict[str, Any]] = []
    # Sort within each group by last5_coverage desc, then last5_steps asc
    groups = sorted({m.group for m in models}, key=lambda g: (int(g.split("agents")[0]), g))
    ordered_models: List[TrainedModel] = []
    for g in groups:
        gms = [m for m in models if m.group == g]
        gms.sort(key=lambda m: (-(m.training.get("last5_coverage") or -1.0), m.training.get("last5_steps") or 999.0))
        ordered_models.extend(gms)

    for rank_i, m in enumerate(ordered_models, 1):
        t = m.training
        ag = agent_summary_metrics(m, kind=kind, seed=seed) if kind in m.checkpoints else {}
        dup = sum(x.short == m.short and x.group == m.group for x in models) > 1
        disp = f"{m.short} ({m.run_dir.name[-6:]})" if dup else m.short
        if m.status != "done":
            disp += f" [{m.status}]"
        elif not m.checkpoints:
            disp += " [no-ckpt]"
        rows.append({
            "catalog_order": rank_i,
            "group": m.group,
            "display": disp,
            "short": m.short,
            "condition": m.condition,
            "seed": m.seed,
            "status": m.status,
            "updates": t.get("train_updates"),
            "last5_coverage": t.get("last5_coverage"),
            "best_coverage": t.get("best_coverage"),
            "best_coverage_update": t.get("best_coverage_update"),
            "last5_steps": t.get("last5_steps"),
            "last5_collisions": t.get("last5_collisions"),
            "first_0.95": t.get("first_update_at_target"),
            "wall_hours": t.get("wall_hours"),
            "last10_entropy": t.get("last10_entropy"),
            "replay_coverage": ag.get("final_coverage"),
            "replay_steps": ag.get("steps"),
            "gini_discovery": ag.get("gini_discovery"),
            "min_over_mean_discovery": ag.get("min_over_mean_discovery"),
            "mean_overlap_pct": ag.get("mean_overlap_pct"),
            "mean_idle_pct": ag.get("mean_idle_pct"),
            "key": m.key,
        })

    if regenerate or not out_path.exists():
        fig = Figure(figsize=(19.0, 0.34 * len(rows) + 2.6))
        axes = fig.subplots(1, 4, sharey=True)
        group_colors = {
            "4agents_1x1_map": "#1f77b4",
            "4agents_5x5_local": "#9467bd",
            "16agents_5x5_local": "#ff7f0e",
            "64agents_5x5_local": "#2ca02c",
        }
        y = np.arange(len(rows))
        cols = [group_colors.get(r["group"], "tab:gray") for r in rows]

        # Panel 1: Eval Coverage (last5 bar + best dot)
        covs = [float(r["last5_coverage"] or 0.0) for r in rows]
        bests = [float(r["best_coverage"] or 0.0) for r in rows]
        axes[0].barh(y, covs, color=cols, alpha=0.82, height=0.72, label="Last-5 eval coverage")
        axes[0].scatter(bests, y, color="black", marker="D", s=22, zorder=4, label="Best eval coverage")
        axes[0].axvline(0.95, color="crimson", ls="--", lw=1.1, label="0.95 target")
        axes[0].set_xlim(0.35, 1.0)
        axes[0].set_xlabel("Eval coverage")
        axes[0].set_title("1. Convergence Coverage\n(bar = last5, diamond = best)", fontsize=9.5)
        axes[0].legend(fontsize=7.5, loc="lower left")

        # Panel 2: Eval Steps (last5)
        stps = [float(r["last5_steps"] or 120.0) for r in rows]
        axes[1].barh(y, stps, color=cols, alpha=0.82, height=0.72)
        axes[1].axvline(120.0, color="gray", ls=":", lw=1.0)
        axes[1].set_xlabel("Eval steps (lower = faster, cap 120)")
        axes[1].set_title("2. Exploration Speed\n(last 5 eval mean steps)", fontsize=9.5)

        # Panel 3: Sample Efficiency (First update >= 0.95)
        nr_val = 2240.0
        hits = [float(r["first_0.95"]) if r["first_0.95"] is not None else nr_val for r in rows]
        bar_cols_3 = [c if r["first_0.95"] is not None else "#d3d3d3" for c, r in zip(cols, rows)]
        axes[2].barh(y, hits, color=bar_cols_3, alpha=0.85, height=0.72)
        axes[2].axvline(2000.0, color="crimson", ls="--", lw=1.0)
        axes[2].set_xlim(0, 2380)
        axes[2].set_xticks([25, 500, 1000, 1500, 2000, int(nr_val)])
        axes[2].set_xticklabels(["25", "500", "1000", "1500", "2000", "NR"])
        axes[2].set_xlabel("Update first reaching 0.95 (NR = not reached)")
        axes[2].set_title("3. Sample Efficiency\n(first update >= 0.95 coverage)", fontsize=9.5)

        # Panel 4: Eval Collisions (log1p or linear with text) & Replay Gini
        colls = [float(r["last5_collisions"] or 0.0) for r in rows]
        axes[3].barh(y, colls, color=cols, alpha=0.82, height=0.72)
        for yi, c_val, r in zip(y, colls, rows):
            g_txt = f" | Gini {r['gini_discovery']:.2f}" if r.get("gini_discovery") is not None else ""
            axes[3].text(c_val + 5.0, yi, f"{c_val:.1f}{g_txt}", va="center", fontsize=7)
        axes[3].set_xlim(0, max(colls) * 1.38 if colls else 100.0)
        axes[3].set_xlabel("Eval collisions / ep (+ replay Gini annotation)")
        axes[3].set_title("4. Collision Rate & Agent Fairness\n(last5 collisions & discovery Gini)", fontsize=9.5)

        group_short = {
            "4agents_1x1_map": "4a 1x1",
            "4agents_5x5_local": "4a 5x5",
            "16agents_5x5_local": "16a 5x5",
            "64agents_5x5_local": "64a 5x5",
        }
        axes[0].set_yticks(y)
        axes[0].set_yticklabels([f"[{group_short.get(r['group'], r['group'])}] {r['display']}" for r in rows], fontsize=7.8)
        axes[0].invert_yaxis()
        for ax in axes:
            ax.grid(axis="x", alpha=0.3)

        # Group separator lines
        for i in range(1, len(rows)):
            if rows[i]["group"] != rows[i - 1]["group"]:
                for ax in axes:
                    ax.axhline(i - 0.5, color="black", lw=1.0, alpha=0.5)

        fig.suptitle("Section 7 Track A — Complete Visual Comparison Across All 33 Trained Models & Attempts (Sorted Within Each Scale Group)", fontsize=11)
        fig.tight_layout()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=145, bbox_inches="tight")

    # Stage 1a 21-run condition summary chart
    if regenerate or not stage1a_out_path.exists():
        s1a_rows = [r for r in rows if r["group"] == "4agents_1x1_map"]
        cond_order = ["base", "pilot_C0", "C0", "C0b", "C1", "C2", "C3", "C4"]
        fig2 = Figure(figsize=(17.0, 4.4))
        axes2 = fig2.subplots(1, 4)
        metrics_s1a = (
            ("last5_coverage", "Eval Coverage (last 5)", 0.95),
            ("last5_steps", "Eval Steps (last 5)", None),
            ("last5_collisions", "Eval Collisions / ep", None),
            ("mean_overlap_pct", "Replay Path Overlap (%)", None),
        )
        x = np.arange(len(cond_order))
        for m_i, (k, title, hline) in enumerate(metrics_s1a):
            ax = axes2[m_i]
            means, stds = [], []
            for cx, cond in enumerate(cond_order):
                sub = [r for r in s1a_rows if r["condition"] == cond and r["status"] == "done" and r.get(k) is not None]
                vals = [float(r[k]) for r in sub]
                means.append(float(np.mean(vals)) if vals else np.nan)
                stds.append(float(np.std(vals)) if len(vals) > 1 else 0.0)
                for r in sub:
                    ax.scatter(cx, float(r[k]), color="black", s=24, zorder=4, alpha=0.75)
            ax.bar(x, means, yerr=stds, capsize=3, color="#1f77b4", alpha=0.78)
            if hline is not None:
                ax.axhline(hline, color="crimson", ls="--", lw=1.0)
            if k == "last5_coverage":
                ax.set_ylim(0.92, 0.97)
            ax.set_xticks(x)
            ax.set_xticklabels(cond_order, rotation=35, ha="right", fontsize=8.5)
            ax.set_title(title, fontsize=9.5)
            ax.grid(axis="y", alpha=0.3)
        fig2.suptitle("Stage 1a (4agents_1x1_map, 21 Runs) Reward Scaling Comparison: 3-Seed Mean +/- Std & Individual Seeds", fontsize=10.5)
        fig2.tight_layout()
        stage1a_out_path.parent.mkdir(parents=True, exist_ok=True)
        fig2.savefig(stage1a_out_path, dpi=145, bbox_inches="tight")

    return rows


def plot_trackB_visual_leaderboards(models: Sequence[TrainedModel], records: Sequence[Dict[str, Any]],
                                    suites: Sequence[Suite], out_path: Path, sub_out_path: Path,
                                    kinds: Sequence[str] = ("best", "last"), regenerate: bool = False) -> Dict[str, List[Dict[str, Any]]]:
    """Section 7 Track B: Multi-metric visual leaderboards for all common benchmark suites + best-vs-last & large4 grid."""
    import numpy as np
    from matplotlib.figure import Figure

    by_key = {m.key: m for m in models}
    active_suites = [s for s in suites if suite_records(records, s, models)]
    tables_by_suite: Dict[str, List[Dict[str, Any]]] = {}

    for s in active_suites:
        sr = suite_records(records, s, models)
        rows_ = [(m.key, k) for m in models if m.group == s.group for k in kinds
                 if any(r["model"] == m.key and r["kind"] == k for r in sr)]
        if not rows_:
            continue
        conds = list(s.conditions)
        nom = "none" if "none" in conds else ("ideal" if "ideal" in conds else conds[0])
        mat = matrix(sr, rows_, conds)
        table: List[Dict[str, Any]] = []
        for m_key, k in rows_:
            rs_all = [r for r in sr if r["model"] == m_key and r["kind"] == k]
            row: Dict[str, Any] = {"model": by_key[m_key].short, "kind": k, "key": m_key}
            rates, step_meds = [], []
            nom_steps = {r["seed"]: r["steps"] for r in rs_all if r["condition"] == nom}
            worst_regret = 0.0
            for c in conds:
                st_ = mat[(m_key, k, c)]
                row[f"{c}_success"] = f"{st_['success']}/{st_['n']}" if st_ else "-"
                row[f"{c}_sr"] = st_.get("success_rate") if st_ else None
                row[f"{c}_steps"] = st_.get("steps_median", "-") if st_ else "-"
                if st_ and st_["n"] == s.seeds:
                    rates.append(st_["success_rate"])
                    step_meds.append(st_["steps_median"])
                if c != nom and nom_steps:
                    diffs = [r["steps"] - nom_steps[r["seed"]] for r in rs_all if r["condition"] == c and r["seed"] in nom_steps]
                    if diffs:
                        worst_regret = max(worst_regret, float(np.median(diffs)))
            row["conditions_done"] = f"{len(rates)}/{len(conds)}"
            row["mean_success_rate"] = round(float(np.mean(rates)), 3) if len(rates) == len(conds) else None
            row["mean_steps_median"] = round(float(np.mean(step_meds)), 1) if len(step_meds) == len(conds) else None
            row["coll_per_step"] = round(sum(r["collisions"] for r in rs_all) / max(1, sum(r["steps"] for r in rs_all)), 2)
            row["travel_per_explored"] = round(sum(r.get("travel_cells", 0) for r in rs_all) / max(1, sum(r.get("explored_free", 0) for r in rs_all)), 3)
            row["worst_step_regret"] = round(worst_regret, 1)
            table.append(row)
        table.sort(key=lambda r: (
            r["mean_success_rate"] is None,
            -(r["mean_success_rate"] or 0.0),
            r["mean_steps_median"] if r["mean_steps_median"] is not None else 999.0,
            r["coll_per_step"],
        ))
        for idx, r in enumerate(table, 1):
            r["rank"] = idx if r["mean_success_rate"] is not None else None
        tables_by_suite[s.name] = table

    if (regenerate or not out_path.exists()) and tables_by_suite:
        fig = Figure(figsize=(18.5, 4.2 * len(tables_by_suite)))
        axes = np.atleast_2d(fig.subplots(len(tables_by_suite), 3, gridspec_kw={"width_ratios": [1.35, 1.0, 1.0]}))
        for s_idx, (sname, table) in enumerate(tables_by_suite.items()):
            s = next(x for x in active_suites if x.name == sname)
            conds = list(s.conditions)
            ylabels = [f"#{r['rank'] or '-'} {r['model']} ({r['kind']})" for r in table]
            y = np.arange(len(table))

            # Col 1: Condition-by-condition + Mean Success Rate & Median Steps Heatmap
            ax0 = axes[s_idx, 0]
            sr_mat = np.array([[float(r.get(f"{c}_sr") or 0.0) for c in conds] + [float(r.get("mean_success_rate") or 0.0)]
                               for r in table], dtype=float)
            im = ax0.imshow(sr_mat, cmap="Greens", vmin=0.0, vmax=1.0, aspect="auto")
            ax0.set_xticks(range(len(conds) + 1))
            ax0.set_xticklabels(conds + ["Mean SR"], fontsize=8.5)
            ax0.set_yticks(y)
            ax0.set_yticklabels(ylabels, fontsize=8)
            for i, r in enumerate(table):
                for j, c in enumerate(conds):
                    val = sr_mat[i, j]
                    ax0.text(j, i, f"{val:.0%}\n({r[f'{c}_steps']}st)", ha="center", va="center", fontsize=7.2,
                             color="white" if val > 0.55 else "black")
                m_val = sr_mat[i, len(conds)]
                ax0.text(len(conds), i, f"{m_val:.1%}\n({r['mean_steps_median']}st)", ha="center", va="center",
                         fontsize=7.5, fontweight="bold", color="white" if m_val > 0.55 else "black")
            ax0.set_title(f"{sname} ({s.agents}a {s.map_tiles}) — Ranked Success Rate & Median Steps", fontsize=9.5)

            # Col 2: Mean Steps vs Worst-Condition Step Regret
            ax1 = axes[s_idx, 1]
            h = 0.36
            st_vals = [float(r["mean_steps_median"] or 0.0) for r in table]
            reg_vals = [float(r["worst_step_regret"] or 0.0) for r in table]
            ax1.barh(y - h / 2, st_vals, height=h, color="tab:blue", label="Mean median steps")
            ax1.barh(y + h / 2, reg_vals, height=h, color="tab:red", label="Worst-condition step regret (+st)")
            ax1.set_yticks(y)
            ax1.set_yticklabels(ylabels, fontsize=7.5)
            ax1.invert_yaxis()
            ax1.set_xlabel("Steps")
            ax1.set_title(f"{sname} — Speed & Worst-Case Step Regret", fontsize=9.5)
            ax1.legend(fontsize=7.5, loc="lower right")
            ax1.grid(axis="x", alpha=0.3)

            # Col 3: Collisions per Step & Travel Efficiency
            ax2 = axes[s_idx, 2]
            c_vals = [float(r["coll_per_step"] or 0.0) for r in table]
            t_vals = [float(r["travel_per_explored"] or 0.0) * 10.0 for r in table]
            ax2.barh(y - h / 2, c_vals, height=h, color="tab:orange", label="Collisions / step")
            ax2.barh(y + h / 2, t_vals, height=h, color="tab:purple", label="Travel / explored (x10)")
            ax2.set_yticks(y)
            ax2.set_yticklabels(ylabels, fontsize=7.5)
            ax2.invert_yaxis()
            ax2.set_xlabel("Rate / Scaled Ratio")
            ax2.set_title(f"{sname} — Safety (Coll/Step) & Travel Efficiency", fontsize=9.5)
            ax2.legend(fontsize=7.5, loc="lower right")
            ax2.grid(axis="x", alpha=0.3)

        fig.suptitle("Section 7 Track B — Common Benchmark Multi-Metric Visual Leaderboard Across All Suites", fontsize=11)
        fig.tight_layout()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=145, bbox_inches="tight")

    # Sub-figure: Best vs Last checkpoint effect + 4agents_5x5_local (large4) scale generalization grid
    if regenerate or not sub_out_path.exists():
        fig2 = Figure(figsize=(18.0, 4.8))
        axes2 = fig2.subplots(1, 3)

        # Panel 1 & 2: Best vs Last across large16_faults and large64_comm + large64_faults
        for p_idx, sname in enumerate(("large16_faults", "large64_comm")):
            ax = axes2[p_idx]
            tbl = tables_by_suite.get(sname, [])
            m_keys = []
            for r in tbl:
                if r["key"] not in m_keys:
                    m_keys.append(r["key"])
            x = np.arange(len(m_keys))
            w = 0.35
            metric_key = "mean_success_rate" if sname == "large16_faults" else "mean_steps_median"
            best_v, last_v = [], []
            for mk in m_keys:
                rb = next((r for r in tbl if r["key"] == mk and r["kind"] == "best"), {})
                rl = next((r for r in tbl if r["key"] == mk and r["kind"] == "last"), {})
                best_v.append(float(rb.get(metric_key) or 0.0) * (100.0 if metric_key == "mean_success_rate" else 1.0))
                last_v.append(float(rl.get(metric_key) or 0.0) * (100.0 if metric_key == "mean_success_rate" else 1.0))
            ax.bar(x - w / 2, best_v, width=w, color="tab:cyan", edgecolor="black", lw=0.5, label="best checkpoint")
            ax.bar(x + w / 2, last_v, width=w, color="tab:blue", edgecolor="black", lw=0.5, label="last checkpoint")
            ax.set_xticks(x)
            ax.set_xticklabels([by_key[mk].short for mk in m_keys], rotation=30, ha="right", fontsize=8)
            ax.set_ylabel("Mean Success Rate (%)" if metric_key == "mean_success_rate" else "Mean Median Steps (lower = better)")
            ax.set_title(f"{sname}: 'best' vs 'last' Checkpoint Selection", fontsize=9.5)
            ax.legend(fontsize=8)
            ax.grid(axis="y", alpha=0.3)

        # Panel 3: 4agents_5x5_local (large_4) scale-generalization compare_grid from cached records
        ax3 = axes2[2]
        l4_recs = [r for r in records if by_key.get(r["model"]) and by_key[r["model"]].group == "4agents_5x5_local"]
        if l4_recs:
            ag_list = [4, 16, 64]
            map_list = ["1x1", "3x3", "5x5"]
            mat_l4 = np.full((len(ag_list), len(map_list)), np.nan)
            for i_a, ag_n in enumerate(ag_list):
                for j_m, mp_t in enumerate(map_list):
                    sub = [r["coverage"] for r in l4_recs if r["agents"] == ag_n and r["map"] == mp_t]
                    if sub:
                        mat_l4[i_a, j_m] = float(np.mean(sub))
            im3 = ax3.imshow(mat_l4, cmap="YlGnBu", vmin=0.3, vmax=1.0, aspect="auto")
            ax3.set_xticks(range(len(map_list)))
            ax3.set_xticklabels([f"map {m}" for m in map_list])
            ax3.set_yticks(range(len(ag_list)))
            ax3.set_yticklabels([f"{a} agents" for a in ag_list])
            for i_a in range(len(ag_list)):
                for j_m in range(len(map_list)):
                    v = mat_l4[i_a, j_m]
                    if not np.isnan(v):
                        ax3.text(j_m, i_a, f"cov {v:.3f}", ha="center", va="center", fontsize=8.5,
                                 color="white" if v > 0.65 else "black")
            ax3.set_title("4a base s7 (4agents_5x5_local) Cross-Scale Grid\n(Mean Coverage across none/actuator/shutdown, n=135 eps)", fontsize=9.5)
            fig2.colorbar(im3, ax=ax3, fraction=0.04, label="mean final coverage")
        else:
            ax3.text(0.5, 0.5, "No 4agents_5x5_local grid records", ha="center", va="center")
            ax3.axis("off")

        fig2.suptitle("Checkpoint Selection ('best' vs 'last') & 4-Agent Model Cross-Scale Generalization Matrix", fontsize=11)
        fig2.tight_layout()
        sub_out_path.parent.mkdir(parents=True, exist_ok=True)
        fig2.savefig(sub_out_path, dpi=145, bbox_inches="tight")

    return tables_by_suite


