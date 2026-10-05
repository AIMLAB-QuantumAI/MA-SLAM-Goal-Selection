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
INFO_VERSION = 2                                          # bump when model_info.json's content changes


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
    if not ev:
        return {"train_updates": len(tr)}

    def col(rs, k):
        return [float(r[k]) for r in rs if r.get(k) not in (None, "")]

    last5 = ev[-5:]
    cov = col(ev, "coverage")
    best_i = max(range(len(ev)), key=lambda i: cov[i])
    first_hit = next((int(r["update"]) for r in ev if float(r["coverage"]) >= target), None)
    out = {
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
    """Training-time evaluation points from metrics.csv: update, coverage, steps, collisions."""
    path = run_dir / "metrics.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        ev = [r for r in csv.DictReader(f) if r.get("mode") == "eval"]
    return {"update": [int(r["update"]) for r in ev], "coverage": [float(r["coverage"]) for r in ev],
            "steps": [float(r["steps"]) for r in ev], "collisions": [float(r["collisions"]) for r in ev]}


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


def model_card_markdown(m: TrainedModel, snapshot_kind: str = "last", snapshot_seed: int = 7, notes: Sequence[str] = (),
                        image_base: Optional[str] = None) -> str:
    """A markdown card for the notebook's model register: '####' heading, facts as bullets, the 1x2 snapshot image
    (path relative to notebooks/), and memo bullets (``notes``; a placeholder when empty)."""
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
    if t.get("train_faults_per_update") is not None:
        lines.append(f"- 학습 중 고장: update당 {t['train_faults_per_update']:.2f}건, 활성 로봇 비율 {t['train_active_frac']:.3f}")
    if snapshot_kind in m.checkpoints:
        base = f"../outputs/{m.key}/benchmark/" if image_base is None else image_base   # default: relative to notebooks/
        rel = f"{base}{snapshot_path(m, snapshot_kind, snapshot_seed).name}"
        lines += [f"- 시뮬레이션(학습 조건, `{snapshot_kind}`, 시드 {snapshot_seed}): 왼쪽 초기화, 오른쪽 종료", "",
                  f"![{m.short} 초기화 / 종료]({rel})", ""]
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
