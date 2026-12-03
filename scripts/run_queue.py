"""Unattended training queue: runs train.py configurations one after another and archives every finished run into
``model/`` so it can be analyzed, visualized and replayed later from ``notebooks/02_analyze_visualize.ipynb``.

Each entry goes through ``run_campaign.run_one`` (checkpoint backup -> train.py -> immutable
``checkpoints/campaign/<run>_<hash>/`` copy) and then ``archive_run.archive_run`` (``model/<name>/`` with the
checkpoints, config.json and a manifest pointing at ``runs/<run>_<ts>/`` and ``logs/<name>/train.log``; ``<name>`` is
the run's shared ``run_naming`` name, ``<YYYYMMDD>_<HHMMSS>_<W>x<H>_<N>agents_<run>``). The run's full stdout, captured
in the queue folder while it trains, is then moved to ``logs/<name>/stdout.log``. The archive is copied from the
immutable ``checkpoints/campaign/`` copy, never from the live ``checkpoints/`` alias. On top of that, for runs nobody
is watching:

- the queue file is re-read before every run, so pending entries can be added, removed or reordered while it runs;
- an entry whose run name already has an archive under ``model/`` (any commit) is skipped, so a restarted queue
  never retrains a finished run; one that was trained and protected but not archived is archived without retraining
  -- found hash-independently, by a COMPLETED protection under ``checkpoints/campaign/<name>_*``: both ``best_*.pth``
  and ``last_*.pth`` (what ``run_campaign.run_one`` writes only once a run has fully finished; a folder with just
  one of the two means protecting was cut short, and is not a completed protection) AND, when its ``protected.json``
  marker exists (``run_campaign.run_one`` writes it right after hash-verifying both copies), a sha256 match against
  that marker -- so a file left truncated by a crash during the second copy is not mistaken for a finished one. A
  folder made before ``protected.json`` existed (including by an older ``run_campaign.py``, or by tonight's
  already-running queue) has no marker and falls back to "both files present" (legacy). Among all such complete
  protections, the one actually used is paired with the ``runs/<name>_<YYYYmmdd_HHMMSS>`` directory that produced
  it -- the newest one whose ``config.json`` mtime is no later than the protection's OLDEST checkpoint mtime
  (``config.json`` is written once, at the very start of training, before any checkpoint; ``shutil.copy2`` preserves
  a checkpoint's original mtime through every copy) -- and the newest complete protection that has such a pairing
  is the one archived, from that paired run dir. This replaces an earlier, simpler rule ("checkpoint mtime no older
  than the newest ``runs/<name>_*/config.json`` mtime" alone) that made a complete, unarchived protection invisible
  once a LATER attempt -- one that never itself protected -- wrote a newer ``config.json``; explicit pairing finds
  the protection's own, possibly older, run dir instead of comparing against whatever run dir happens to be newest.
  A complete protection with no pairable run dir at all (its ``runs/`` entry is gone) cannot be archived correctly
  and is set aside rather than used, see the quarantine step below. Before archiving a paired protection, its run
  dir's ``config.json`` is compared against the entry's current overrides (including ``map-tiles`` and a
  ``--*-json`` option the entry no longer passes at all); a definite mismatch (a reused run name whose overrides
  changed since that folder was made) raises instead of archiving the wrong run under the new entry;
- before (re)training an entry, every ``checkpoints/campaign/<name>_*`` folder that cannot be used as an existing
  protection is renamed aside -- never deleted -- so it cannot sit where ``run_campaign.run_one`` is about to write
  and trip its own "already holds a protected checkpoint" refusal, which would otherwise leave the run neither
  trainable nor archivable: an INCOMPLETE one (a previous attempt's cut-short or hash-mismatched copy) is renamed
  to ``"<folder>__incomplete_<YYYYmmdd_HHMMSS>"``; a COMPLETE one with no pairable run dir is renamed to
  ``"<folder>__unpaired_<YYYYmmdd_HHMMSS>"`` (nothing to archive it from). A completed protection that IS paired is
  never touched here -- it is what gets archived instead of retraining;
- a failed run is retried once after ``--retry-wait-s``, then recorded as failed, and the queue moves on;
- before the first run it waits until no process whose command line matches ``--wait-for-exit`` is alive and no
  ``--wait-for-absent`` path exists, for ``--settle-checks`` consecutive checks (another project's training queue
  must finish first -- it is never run in parallel with this one);
- before each run it waits until the GPU has ``--min-free-gpu-mib`` free (another job may share the GPU);
- creating ``<out-dir>/STOP`` stops the queue before the next run (checked between runs and while waiting);
- Windows is kept awake while the queue runs.

The queue file has the same format as ``run_campaign.py --grid``: a JSON list of ``{"run_name": ..., <train.py
option without "--">: value, ...}`` objects.

    python scripts/run_queue.py --queue docs/large_scale/campaign_large64_queue.json --out-dir logs/<YYYYMMDD>_<HHMMSS>_queue_<name>
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
sys.dont_write_bytecode = True

import archive_run  # noqa: E402
import run_campaign  # noqa: E402

RUNS_DIR = ROOT / "runs"
MODEL_DIR = ROOT / "model"
LOGS_DIR = ROOT / "logs"
BEST_CKPT_NAME = "best_masked_ippo_frontier.pth"
LAST_CKPT_NAME = "last_masked_ippo_frontier.pth"

# train.py CLI options whose value is a JSON object/array serialized to text (run_campaign._train_args) and stored
# in config.json as that same text (train.py's _json_object validates but does not parse it) -- comparing these
# against an entry's override needs a json.loads on both sides instead of plain equality.
_JSON_OVERRIDE_KEYS = frozenset({"reward-json", "fault-json", "comm-json", "robot-limits-json"})


def load_queue(path: Path) -> List[Dict[str, Any]]:
    entries = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError(f"{path}: expected a JSON list of run entries, got {type(entries).__name__}")
    names = []
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict) or not entry.get("run_name"):
            raise ValueError(f"{path}: entry {i} has no run_name")
        names.append(entry["run_name"])
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ValueError(f"{path}: duplicate run_name(s) {duplicates}")
    return entries


def is_archived(run_name: str, model_dir: Path = MODEL_DIR) -> bool:
    """Some ``model/*/manifest.json`` belongs to this run name (its config's ``run_name`` or its label), whatever
    the folder is called or the commit was -- matched exactly, so ``large64_C0`` is not satisfied by ``large64_C0_mesh``."""
    for manifest_path in Path(model_dir).glob("*/manifest.json"):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if run_name in ((manifest.get("config") or {}).get("run_name"), manifest.get("label")):
            return True
    return False


def next_pending(entries: Iterable[Dict[str, Any]], finished: Iterable[str],
                 model_dir: Path = MODEL_DIR) -> Optional[Dict[str, Any]]:
    """First entry neither handled in this queue session (``finished``: archived or failed) nor archived earlier."""
    finished = set(finished)
    for entry in entries:
        if entry["run_name"] not in finished and not is_archived(entry["run_name"], model_dir):
            return entry
    return None


def find_run_dir(run_name: str, since: float = 0.0, runs_dir: Path = RUNS_DIR) -> Path:
    """Newest ``runs/<run_name>_<YYYYMMDD>_<HHMMSS>/`` (exact name match) whose config.json is no older than ``since``."""
    pattern = re.compile(rf"^{re.escape(run_name)}_\d{{8}}_\d{{6}}$")
    candidates = [p.parent for p in Path(runs_dir).glob("*/config.json")
                  if pattern.match(p.parent.name) and p.stat().st_mtime >= since - 1.0]
    if not candidates:
        raise FileNotFoundError(f"no {runs_dir}/{run_name}_<timestamp>/config.json written after the run started")
    return max(candidates, key=lambda p: (p / "config.json").stat().st_mtime)


def _json_override_value(value: Any) -> Any:
    """An override value (or a config.json string) normalized for comparison: a dict/list override is used as-is,
    a JSON-text override or config field is parsed, anything else (already-bad JSON, a non-JSON field) is returned
    unchanged so it simply compares unequal instead of raising."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _parse_map_tiles_literal(text: Any) -> Optional[Tuple[int, int]]:
    """Mirrors train.py's ``parse_map_tiles`` (train.py:296) without importing train.py: the plain ``"TXxTY"`` form
    (positive integers) parses to ``(tiles_x, tiles_y)``; anything else -- a malformed value, or any other form
    ``parse_map_tiles`` itself would reject -- returns ``None`` instead of raising, so a mismatch check can skip it
    rather than guess at it."""
    parts = str(text).lower().split("x")
    if len(parts) != 2 or not all(p.strip().isdigit() and int(p) >= 1 for p in parts):
        return None
    return int(parts[0]), int(parts[1])


def _config_json_field_nonempty(value: Any) -> bool:
    """True if a config.json ``*_json`` field (the literal option text train.py stored there, or ``None`` if the
    option was never passed to that run) represents an actual override. ``None``, ``""`` and JSON text that parses
    to an empty ``{}``/``[]`` all mean nothing was overridden -- the same as the option being absent -- so none of
    those count."""
    if value is None or value == "":
        return False
    parsed = _json_override_value(value)
    return not (isinstance(parsed, (dict, list)) and not parsed)


def config_mismatches(config: Dict[str, Any], overrides: Dict[str, Any]) -> List[str]:
    """Override keys (train.py long-option names without '--', as the queue file spells them) whose value
    definitely disagrees with ``config`` (a run's config.json, i.e. ``dataclasses.asdict(PPOConfig)`` at train.py's
    field names). An override key maps to a config field by replacing '-' with '_'; a key with no field of that
    name is skipped rather than guessed at, EXCEPT ``map-tiles``, which has no single config.json field of its own
    (train.py's ``parse_args`` spreads it across ``map_width``/``map_height``/``map_tiles_x``/``map_tiles_y``) and
    is instead compared against ``map_tiles_x``/``map_tiles_y`` directly, parsing the override the same simple way
    train.py's own ``parse_map_tiles`` does (:func:`_parse_map_tiles_literal`); a value that does not parse that
    way, or a config missing either field, is skipped rather than guessed at. ``reward-json``/``fault-json``/
    ``comm-json``/``robot-limits-json`` are compared as parsed JSON, since config.json stores them as the literal
    text passed on the command line, not as the override's own dict/list; one of these keys the entry does NOT
    pass at all is also checked -- if ``config`` still holds a non-empty value for it (:func:`_config_json_field_
    nonempty`), that is reported too, since it means the run this folder holds was actually trained with an
    override the current entry no longer requests."""
    mismatches = []
    for key, value in overrides.items():
        if key == "map-tiles":
            tiles = _parse_map_tiles_literal(value)
            if tiles is not None and "map_tiles_x" in config and "map_tiles_y" in config:
                if (config["map_tiles_x"], config["map_tiles_y"]) != tiles:
                    mismatches.append(key)
            continue
        field = key.replace("-", "_")
        if field not in config:
            continue
        config_value = config[field]
        if key in _JSON_OVERRIDE_KEYS:
            if _json_override_value(config_value) != _json_override_value(value):
                mismatches.append(key)
        elif config_value != value:
            mismatches.append(key)
    for key in _JSON_OVERRIDE_KEYS - overrides.keys():
        field = key.replace("-", "_")
        if field in config and _config_json_field_nonempty(config[field]):
            mismatches.append(key)
    return mismatches


def parse_nvidia_smi(text: str) -> Optional[int]:
    """Free MiB on the first GPU from ``nvidia-smi --query-gpu=memory.total,memory.used --format=csv,noheader,nounits``."""
    for line in text.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2:
            try:
                return int(float(parts[0])) - int(float(parts[1]))
            except ValueError:
                return None
    return None


def gpu_free_mib() -> Optional[int]:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=30, check=True).stdout
    except (FileNotFoundError, subprocess.SubprocessError):
        return None
    return parse_nvidia_smi(out)


def cmdline_matches(argv: List[str], patterns: List[str], exclude_substring: str = "run_queue.py") -> bool:
    """A pattern must appear in a single argument token that has no whitespace -- an executable or script path such
    as ``logs/gate_a_260928/.../run_gate_a_queue_260928.sh`` -- not merely somewhere inside a ``-c "..."`` command
    string (a shell loop that only *watches* the other job's log mentions its path too, and must not block us).
    Command lines mentioning ``exclude_substring`` are this runner or its launcher, which carry the patterns as
    their own arguments."""
    if any(exclude_substring in token for token in argv):
        return False
    return any(p in token for token in argv if not any(c.isspace() for c in token) for p in patterns)


def matching_processes(patterns: List[str], exclude_substring: str = "run_queue.py") -> List[str]:
    """``"<pid> <command line>"`` of every other live process whose command line matches (:func:`cmdline_matches`)."""
    import psutil

    me = psutil.Process().pid
    found = []
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            argv = list(proc.info["cmdline"] or [])
        except (psutil.Error, TypeError):
            continue
        if proc.info["pid"] != me and argv and cmdline_matches(argv, patterns, exclude_substring):
            found.append(f"{proc.info['pid']} {' '.join(argv)[:160]}")
    return found


def prevent_sleep() -> bool:
    """Keep Windows awake for as long as this process lives (released automatically when it exits)."""
    if sys.platform != "win32":
        return False
    import ctypes

    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    return bool(ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED))


class Queue:
    def __init__(self, queue_path: Path, out_dir: Path, model_dir: Path = MODEL_DIR, min_free_gpu_mib: int = 0,
                 poll_s: float = 300.0, retry_wait_s: float = 600.0,
                 wait_for_exit: Optional[List[str]] = None, wait_for_absent: Optional[List[Path]] = None,
                 settle_checks: int = 2,
                 campaign_dir: Path = run_campaign.CAMPAIGN_DIR, runs_dir: Path = RUNS_DIR, logs_dir: Path = LOGS_DIR,
                 run_one: Callable[..., Optional[Dict[str, Any]]] = run_campaign.run_one,
                 archive: Callable[..., Dict[str, Any]] = archive_run.archive_run,
                 git_hash: Callable[[], str] = run_campaign.git_short_hash,
                 free_mib: Callable[[], Optional[int]] = gpu_free_mib,
                 processes: Callable[[List[str]], List[str]] = matching_processes,
                 sleep: Callable[[float], None] = time.sleep):
        self.queue_path = Path(queue_path)
        self.out_dir = Path(out_dir)
        self.model_dir = Path(model_dir)
        self.campaign_dir = Path(campaign_dir)
        self.runs_dir = Path(runs_dir)
        self.logs_dir = Path(logs_dir)
        self.min_free_gpu_mib = min_free_gpu_mib
        self.poll_s = poll_s
        self.retry_wait_s = retry_wait_s
        self.wait_for_exit = list(wait_for_exit or [])
        self.wait_for_absent = [Path(p) for p in (wait_for_absent or [])]
        self.settle_checks = max(1, settle_checks)
        self._run_one, self._archive, self._git_hash = run_one, archive, git_hash
        self._free_mib, self._processes, self._sleep = free_mib, processes, sleep
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.out_dir / "queue.log"
        self.manifest_path = self.out_dir / "queue_manifest.jsonl"
        self.stop_path = self.out_dir / "STOP"
        self._protected: Dict[str, Tuple[Path, Path]] = {}  # run_name -> (protected_dir, run_dir) pair found/
        # produced by an earlier attempt in this session, so a retry (attempt 2) reuses it instead of re-deriving
        # it (and re-training if it can't)
        self._start_hash: Dict[str, str] = {}  # run_name -> commit seen right before this process itself started
        # training it (set only in run_entry's training branch); a recovered run this process never trained has no
        # entry here, so its true start commit stays correctly unknown (see run_entry)

    def log(self, message: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
        print(line, flush=True)
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def record(self, entry: Dict[str, Any]) -> None:
        with self.manifest_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def stop_requested(self) -> bool:
        return self.stop_path.exists()

    def wait_for_other_jobs(self) -> bool:
        """True once no ``wait_for_exit`` process and no ``wait_for_absent`` path has been seen for ``settle_checks``
        consecutive checks; False if STOP appears while waiting."""
        if not self.wait_for_exit and not self.wait_for_absent:
            return True
        clear = 0
        while True:
            if self.stop_requested():
                return False
            blockers = (self._processes(self.wait_for_exit) if self.wait_for_exit else []) + \
                       [f"path {p}" for p in self.wait_for_absent if p.exists()]
            if blockers:
                clear = 0
                self.log(f"waiting for other jobs to finish ({len(blockers)} blocker(s), checking again in "
                         f"{self.poll_s:.0f}s): " + " | ".join(blockers[:3]))
            else:
                clear += 1
                if clear >= self.settle_checks:
                    return True
                self.log(f"other jobs look finished ({clear}/{self.settle_checks} clear checks)")
            self._sleep(self.poll_s)

    def wait_for_gpu(self) -> bool:
        """True once enough GPU memory is free; False if STOP appears while waiting."""
        if self.min_free_gpu_mib <= 0:
            return True
        while True:
            if self.stop_requested():
                return False
            free = self._free_mib()
            if free is None:
                self.log("nvidia-smi unavailable -- not waiting for GPU memory")
                return True
            if free >= self.min_free_gpu_mib:
                return True
            self.log(f"waiting for GPU memory: {free} MiB free < {self.min_free_gpu_mib} MiB needed "
                     f"(checking again in {self.poll_s:.0f}s)")
            self._sleep(self.poll_s)

    def _protected_dir_candidates(self, name: str) -> List[Path]:
        """Every ``campaign_dir/<name>_<hash>`` directory (exact match: no further ``"_..."``, e.g. no ``"_mesh"``),
        whatever its completeness -- shared by :meth:`_find_protected_pair` (which keeps only the completed, paired
        ones) and :meth:`_quarantine_unusable_protected_dirs` (which sets aside everything else)."""
        if not self.campaign_dir.is_dir():
            return []
        name_pattern = re.compile(rf"^{re.escape(name)}_[^_]+$")
        return [d for d in sorted(self.campaign_dir.iterdir()) if d.is_dir() and name_pattern.match(d.name)]

    def _is_complete_protection(self, d: Path) -> bool:
        """True if ``d`` holds a genuinely finished protection: both ``best_*.pth`` and ``last_*.pth`` (the exact
        names ``run_campaign.run_one`` copies; it raises if either source is missing, so a folder with only one of
        them is a protection that was cut short, not a finished run) AND, when ``d/protected.json`` exists
        (``run_campaign.run_one`` writes it right after hash-verifying both copies), a sha256 match against what it
        recorded -- so a file left truncated by a crash during the second ``shutil.copy2`` is not mistaken for a
        finished one just because both filenames happen to exist. A folder with no marker (written by code older
        than ``run_campaign.run_one``'s marker, including tonight's already-running queue) falls back to the
        legacy signal: both files present."""
        best, last = d / BEST_CKPT_NAME, d / LAST_CKPT_NAME
        if not (best.is_file() and last.is_file()):
            return False
        marker = d / "protected.json"
        if not marker.is_file():
            return True  # legacy: no marker ever written for this folder, both files present
        try:
            recorded = json.loads(marker.read_text(encoding="utf-8")).get("sha256") or {}
        except (OSError, json.JSONDecodeError):
            return False
        return (run_campaign._sha256(best) == recorded.get("best")
                and run_campaign._sha256(last) == recorded.get("last"))

    def _pair_run_dir(self, name: str, protected_dir: Path) -> Optional[Path]:
        """The ``runs/<name>_<YYYYmmdd>_<HHMMSS>`` directory that actually produced ``protected_dir``'s checkpoints:
        the newest one whose ``config.json`` mtime is no later than ``protected_dir``'s OLDEST checkpoint mtime.
        ``config.json`` is written once, at the very start of training, before any checkpoint; ``shutil.copy2`` --
        in both ``run_campaign.run_one`` and ``archive_run.archive_run`` -- preserves each checkpoint's original
        mtime (the moment ``train.py`` itself wrote it) through every copy, so this inequality holds for the run
        that genuinely trained ``protected_dir`` and, in general, does not hold for any later attempt (its
        ``config.json`` is necessarily written after ``protected_dir``'s checkpoints, since that later attempt
        started once this protection already existed). Taking the NEWEST run dir that still satisfies the
        inequality (rather than any run dir that does) picks the attempt immediately preceding the checkpoints --
        the genuine pairing -- over an older, unrelated one. ``None`` if no ``runs/<name>_*`` directory qualifies
        (its entry may have been pruned, or never existed on this checkout).

        When ``protected.json`` records ``train_started_at`` (taken by ``run_campaign.run_one`` just before it
        launched train.py), the run dir must also have written its ``config.json`` at or after that moment: if the
        producing run dir was removed while an EARLIER run dir of the same name remains, that earlier one is not
        mistaken for the producer, and the protection is reported unpaired instead. Folders without that field
        (older markers, or no marker at all) keep the plain inequality above, so that residual case remains for
        them."""
        oldest_ckpt_mtime = min((protected_dir / BEST_CKPT_NAME).stat().st_mtime,
                                (protected_dir / LAST_CKPT_NAME).stat().st_mtime)
        started_at = float("-inf")
        try:
            recorded = json.loads((protected_dir / "protected.json").read_text(encoding="utf-8")).get("train_started_at")
            if isinstance(recorded, (int, float)) and not isinstance(recorded, bool):
                started_at = float(recorded)
        except (OSError, json.JSONDecodeError, AttributeError):
            pass
        run_pattern = re.compile(rf"^{re.escape(name)}_\d{{8}}_\d{{6}}$")
        candidates = [(p.parent, p.stat().st_mtime) for p in self.runs_dir.glob("*/config.json")
                     if run_pattern.match(p.parent.name) and started_at <= p.stat().st_mtime <= oldest_ckpt_mtime]
        if not candidates:
            return None
        return max(candidates, key=lambda item: item[1])[0]

    def _find_protected_pair(self, name: str) -> Optional[Tuple[Path, Path]]:
        """``(protected_dir, run_dir)`` for the newest COMPLETED protection (:meth:`_is_complete_protection`) of
        ``name`` that has a paired run dir (:meth:`_pair_run_dir`) -- "newest" meaning the greatest checkpoint
        mtime among the protections that qualify, so a complete protection with no pairable run dir at all (its
        ``runs/`` entry is gone) is skipped in favor of an older one that does have one, rather than winning and
        then having nothing to archive it from. This -- explicit pairing -- replaces an earlier rule ("checkpoint
        mtime no older than the newest ``runs/<name>_*/config.json`` mtime" alone), which made a COMPLETE,
        unarchived protection invisible once a LATER attempt that never itself protected wrote a newer
        ``config.json``: that rule compared against whichever run dir happened to be newest, not the protection's
        own. A run that crashed before protecting, got only as far as one of the two checkpoints, or has a marker
        whose sha256 no longer matches is simply not a completed protection, so it is correctly not found here and
        is retrained."""
        best: Optional[Tuple[Path, Path, float]] = None
        for d in self._protected_dir_candidates(name):
            if not self._is_complete_protection(d):
                continue
            run_dir = self._pair_run_dir(name, d)
            if run_dir is None:
                continue
            newest_ckpt_mtime = max((d / BEST_CKPT_NAME).stat().st_mtime, (d / LAST_CKPT_NAME).stat().st_mtime)
            if best is None or newest_ckpt_mtime > best[2]:
                best = (d, run_dir, newest_ckpt_mtime)
        return (best[0], best[1]) if best is not None else None

    def _quarantine_unusable_protected_dirs(self, name: str) -> None:
        """Before (re)training ``name``, rename aside every ``campaign_dir/<name>_*`` folder that cannot be used as
        an existing protection, so it cannot sit where ``run_campaign.run_one`` is about to write and trip its own
        "already holds a protected checkpoint" refusal (``any(immutable_dir.glob(...))``), which would otherwise
        leave the run neither trainable nor archivable -- never deletes anything, and never touches a completed
        protection that IS paired (:meth:`_pair_run_dir`), since that one is what :meth:`_find_protected_pair`
        archives instead of retraining. Two cases:

        - NOT a completed protection (:meth:`_is_complete_protection`) -- a previous attempt's cut-short or
          hash-mismatched copy -- renamed to ``"<folder>__incomplete_<YYYYmmdd_HHMMSS>"``;
        - a COMPLETED protection with no pairable run dir at all -- its ``runs/`` entry is gone, so there is
          nothing to archive it from -- renamed to ``"<folder>__unpaired_<YYYYmmdd_HHMMSS>"``.

        Either suffix's extra ``"_"`` makes the folder stop matching the ``^<name>_[^_]+$`` pattern
        :meth:`_protected_dir_candidates` uses, so a renamed folder is never picked up as a candidate again."""
        for d in self._protected_dir_candidates(name):
            if self._is_complete_protection(d):
                if self._pair_run_dir(name, d) is not None:
                    continue
                tag = "unpaired"
            else:
                tag = "incomplete"
            stamp = time.strftime("%Y%m%d_%H%M%S")
            target, suffix = d.with_name(f"{d.name}__{tag}_{stamp}"), 1
            while target.exists():
                suffix += 1
                target = d.with_name(f"{d.name}__{tag}_{stamp}_{suffix}")
            d.rename(target)
            self.log(f"{name}: set aside {tag} protection folder {d.name} -> {target.name} before (re)training")

    def run_entry(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        name = entry["run_name"]
        overrides = {k: v for k, v in entry.items() if k != "run_name"}
        t0 = time.time()
        cached = self._protected.get(name)
        pair = cached or self._find_protected_pair(name)
        if pair is not None:
            protected_dir, run_dir = pair
            # trained and protected by an earlier attempt/session, archiving never finished: do not retrain
            self.log(f"{name}: already protected at {protected_dir} (paired with {run_dir}) -- archiving without "
                     f"retraining")
            if cached is None:
                # a reused run_name whose overrides changed since protected_dir was made would otherwise get that
                # older run's checkpoints archived under the new entry -- catch a definite mismatch before archiving
                config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
                mismatches = config_mismatches(config, overrides)
                if mismatches:
                    raise RuntimeError(
                        f"{name}: {run_dir / 'config.json'} disagrees with this entry's current overrides on "
                        f"{mismatches} -- {protected_dir} looks like an older, unarchived protection left over from "
                        f"a previous version of this run_name, not a match for the entry as it stands now. Rename "
                        f"the entry to a fresh run_name, or archive/remove {protected_dir} by hand, then retry."
                    )
                # remembered across attempts, as the paired (protected_dir, run_dir): a retry must not re-derive it
                # (a later attempt could since have written a still-newer, non-paired config.json for this name)
                self._protected[name] = pair
            # the folder is named "<name>_<hash of the commit that trained it>" -- this is the ONLY record left of
            # that commit (the training that produced it may predate this process, or even this machine's current
            # HEAD, by hours), so git_commit is read from there rather than from self._git_hash() (whatever commit
            # happens to be checked out right now, at re-check time, which trained nothing here). git_commit_start
            # is known only if this same process is the one that started that training (self._start_hash) -- a
            # recovery from an earlier session or an earlier queue restart has no record of what HEAD was when that
            # training actually began, so it stays None rather than reporting today's HEAD as if it were that.
            found_hash = protected_dir.name[len(f"{name}_"):] if protected_dir.name.startswith(f"{name}_") else None
            git_hash = found_hash or self._git_hash()
            start_hash = self._start_hash.get(name)
        else:
            start_hash = self._git_hash()
            self._start_hash[name] = start_hash
            # an incomplete folder, or a complete-but-unpaired one, left over for this run name must not sit where
            # run_one is about to write, or its own "already protected" refusal fires
            self._quarantine_unusable_protected_dirs(name)
            result = self._run_one(name, overrides, self.out_dir)
            run_dir = find_run_dir(name, t0, self.runs_dir)
            git_hash = start_hash
            # run_one names the protected folder with the commit at the END of training; if HEAD moved during the run
            # (e.g. a documentation commit), a folder computed from the start-time hash would not exist
            protected_dir = None  # falls back to the live checkpoints/ alias below if run_one reports no directory
            if isinstance(result, dict) and result.get("immutable_dir"):
                protected_dir = Path(result["immutable_dir"])
                git_hash = str(result.get("git_commit") or start_hash)
            # remembered across attempts: if _archive below raises, attempt 2 reuses this instead of retraining.
            # Not remembered when run_one reported no directory (protected_dir stays None, the live checkpoints/
            # alias) -- a retry must re-derive it, exactly as a fresh attempt would, rather than caching "no dir".
            if protected_dir is not None:
                self._protected[name] = (protected_dir, run_dir)
        manifest = self._archive(run_dir, label=name, model_dir=self.model_dir, checkpoints_dir=protected_dir)
        # run_one captured the run's full stdout in the queue folder; keep it with the run's train.log instead
        stdout_src, stdout_dst = self.out_dir / f"{name}.log", self.logs_dir / manifest["name"] / "stdout.log"
        if stdout_src.exists() and not stdout_dst.exists():
            stdout_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(stdout_src), str(stdout_dst))
        return {
            "run_name": name, "status": "archived", "git_commit_start": start_hash, "git_commit": git_hash,
            "overrides": overrides,
            "name": manifest["name"], "run_dir": archive_run._rel_or_abs(run_dir), "log": manifest.get("source_log"),
            "stdout_log": archive_run._rel_or_abs(stdout_dst) if stdout_dst.exists() else None,
            "model_dir": archive_run._rel_or_abs(self.model_dir / manifest["name"]),
            "protected_dir": archive_run._rel_or_abs(protected_dir), "elapsed_s": round(time.time() - t0, 1),
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }

    def run(self) -> List[str]:
        self.log(f"queue start: {self.queue_path} (commit {self._git_hash()}, model dir {self.model_dir})")
        finished: List[str] = []
        while True:
            if self.stop_requested():
                self.log(f"STOP file found ({self.stop_path}) -- stopping before the next run")
                break
            entry = next_pending(load_queue(self.queue_path), finished, self.model_dir)
            if entry is None:
                self.log("queue empty -- every entry is archived or failed")
                break
            name = entry["run_name"]
            if not self.wait_for_other_jobs() or not self.wait_for_gpu():
                self.log(f"STOP file found while waiting -- {name} not started")
                break
            for attempt in (1, 2):
                self.log(f"start {name} (attempt {attempt}/2)")
                try:
                    result = self.run_entry(entry)
                except Exception as exc:  # one bad run must not take the rest of an unattended queue down with it
                    self.log(f"FAILED {name} (attempt {attempt}/2): {exc!r}\n{traceback.format_exc()}")
                    if attempt == 1 and not self.stop_requested():
                        self._sleep(self.retry_wait_s)
                        if self.wait_for_other_jobs() and self.wait_for_gpu():
                            continue
                    self.record({"run_name": name, "status": "failed", "git_commit": self._git_hash(),
                                 "error": repr(exc), "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
                    break
                self.record(result)
                self.log(f"done {name}: {result['model_dir']} ({result['elapsed_s']:.0f}s)")
                break
            finished.append(name)
        return finished


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queue", required=True, help="JSON list of {run_name, ...train.py overrides} entries")
    parser.add_argument("--out-dir", default="logs/campaign_queue",
                        help="queue.log, queue_manifest.jsonl, per-run stdout logs and the STOP file live here")
    parser.add_argument("--model-dir", default=str(MODEL_DIR), help="where finished runs are archived (default model/)")
    parser.add_argument("--min-free-gpu-mib", type=int, default=0,
                        help="wait before each run until this much GPU memory is free (0 = do not wait)")
    parser.add_argument("--poll-s", type=float, default=300.0, help="seconds between GPU-memory checks")
    parser.add_argument("--retry-wait-s", type=float, default=600.0, help="seconds to wait before retrying a failed run")
    parser.add_argument("--wait-for-exit", action="append", default=[], metavar="SUBSTRING",
                        help="before each run, wait until no other process's command line contains this (repeatable)")
    parser.add_argument("--wait-for-absent", action="append", default=[], metavar="PATH",
                        help="before each run, wait until this path does not exist, e.g. another queue's lock (repeatable)")
    parser.add_argument("--settle-checks", type=int, default=2,
                        help="consecutive clear checks (--poll-s apart) required before starting (default 2)")
    args = parser.parse_args(argv)

    queue = Queue(Path(args.queue), Path(args.out_dir), Path(args.model_dir), args.min_free_gpu_mib, args.poll_s,
                  args.retry_wait_s, wait_for_exit=args.wait_for_exit,
                  wait_for_absent=[Path(p) for p in args.wait_for_absent], settle_checks=args.settle_checks)
    queue.log(f"sleep prevention: {'on' if prevent_sleep() else 'unavailable'}")
    queue.run()


if __name__ == "__main__":
    main()
