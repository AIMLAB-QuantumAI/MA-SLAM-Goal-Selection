"""Checkpoint-protected train.py runner (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md section 0 hard
rule).

``train.py`` always writes to the fixed ``checkpoints/{best,last}_masked_ippo_frontier.pth`` regardless of
``--run-name``, so running several configurations back to back -- even strictly sequentially, never concurrently --
means each run overwrites the previous run's checkpoint before anyone gets to look at it. This script closes that
gap for every run it launches:

  1. ``backup_checkpoints()`` immediately before the run (protects whatever was already there).
  2. Runs ``train.py`` to completion (subprocess, stdout/stderr teed to a log file).
  3. Copies each of ``checkpoints/{best,last}_masked_ippo_frontier.pth`` to the immutable path
     ``checkpoints/campaign/<run_name>_<git_short_hash>/{best,last}_masked_ippo_frontier.pth`` one file at a time,
     and never straight onto that final name: each copy first lands at a temp sibling
     (``<final name>.partial``, which never matches ``*_masked_ippo_frontier.pth``, so nothing -- run_one's own
     "already protected" refusal glob, the queue's candidate/complete checks, ``archive_run.py`` -- mistakes a
     leftover one for a checkpoint), is hash-verified against the source, and only then ``os.replace()``d onto the
     final name. A crash during the second checkpoint's copy therefore can never leave both final filenames present
     without a finished, verified copy behind each one -- the gap the marker below closes for a crash *between* the
     verified replace and the marker write, not for a truncated copy pretending to be finished. Once both copies
     are verified, a ``protected.json`` marker is written into that same directory (``{"run_name", "git_commit",
     "sha256": {"best", "last"}, "train_started_at", "finished_at"}``; ``train_started_at`` is the epoch time taken
     just before ``train.py`` is launched), atomically (temp file + ``os.replace``) -- proof that both
     files are a genuinely finished copy, not just present. ``scripts/run_queue.py`` checks it before treating a
     folder as a completed protection it can reuse; a folder written before this marker existed (or by code older
     than the per-file ``.partial``-then-``os.replace`` step above) falls back to "both final files present" --
     which is safe for a folder made by *this* version's ``run_one`` (a final name only ever exists once fully
     copied and verified) but remains a real, accepted gap for a folder from an older ``run_campaign.py`` or a
     still-running pre-v0.2.38 process, which could leave a truncated file under the final name directly.
  4. Appends one line to ``<out-dir>/campaign_manifest.jsonl`` recording the run's args, seed, git commit, wall time,
     and the sha256 of both checkpoint files.

Campaign runs must never read ``checkpoints/best_*.pth``/``last_*.pth`` (the mutable alias) after this script starts
a second run -- only the immutable ``checkpoints/campaign/<run_name>_<hash>/`` paths this script itself writes.

Grid mode (one JSON file, a list of ``train.py`` argument-override objects):
    python scripts/run_campaign.py --grid docs/large_scale/campaign_stage1a_grid.json --out-dir results/campaign

Single-run mode (ad-hoc):
    python scripts/run_campaign.py --run-name C0_seed7 --seed 7 --total-updates 400 \
        --reward-preset v2 --out-dir results/campaign
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

sys.path.insert(0, str(ROOT / "scripts"))
from nb_utils import backup_checkpoints  # noqa: E402

CHECKPOINTS_DIR = ROOT / "checkpoints"
CAMPAIGN_DIR = CHECKPOINTS_DIR / "campaign"


def git_short_hash() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                               check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "nogit"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _train_args(run_name: str, overrides: Dict[str, Any]) -> List[str]:
    """``overrides`` keys are train.py long-option names without the leading '--' (e.g. 'reward-json',
    'total-updates'); a value of ``True`` emits a bare flag, ``False``/``None`` omits the option entirely."""
    args = ["--run-name", run_name]
    for key, value in overrides.items():
        flag = f"--{key}"
        if isinstance(value, bool):
            if value:
                args.append(flag)
        elif value is not None:
            args += [flag, json.dumps(value) if isinstance(value, (dict, list)) else str(value)]
    return args


def run_one(
    run_name: str, overrides: Dict[str, Any], out_dir: Path, python: str = sys.executable,
    stream: bool = False, dry_run: bool = False,
) -> Optional[Dict[str, Any]]:
    """``stream=True`` (notebook use) runs ``train.py`` through ``nb_utils.run_streaming`` -- live output in the
    cell plus a periodically-redrawn coverage/reward plot -- instead of silently teeing it to ``out_dir``'s log
    file only. ``dry_run=True`` prints the exact command and returns ``None`` without touching checkpoints, the
    same convention ``nb_utils.run_streaming``/the ``01_train_2d_ippo.ipynb`` cells already use."""
    args = _train_args(run_name, overrides)
    if dry_run:
        print(f"[dry run] {run_name}: python train.py {' '.join(args)}")
        return None

    print(f"=== {run_name}: backup_checkpoints() ===", flush=True)
    backup_checkpoints(enabled=True, dry_run=False)

    log_path = out_dir / f"{run_name}.log"
    t0 = time.time()
    if stream:
        from nb_utils import make_metrics_plot, run_streaming

        rc = run_streaming([python, "-u", str(ROOT / "train.py"), *args], run_name, live_plot=make_metrics_plot(t0))
        log_note = "streamed -- see runs/active_exploration/notebook_logs/ and the cell output above"
    else:
        print(f"=== {run_name}: python train.py {' '.join(args)} (log: {log_path}) ===", flush=True)
        with log_path.open("w", encoding="utf-8") as log_f:
            proc = subprocess.run([python, str(ROOT / "train.py"), *args], cwd=ROOT, stdout=log_f, stderr=subprocess.STDOUT)
        rc = proc.returncode
        log_note = str(log_path)
    elapsed = time.time() - t0
    if rc != 0:
        raise RuntimeError(f"{run_name}: train.py exited {rc}; see {log_note}")

    git_hash = git_short_hash()
    immutable_dir = CAMPAIGN_DIR / f"{run_name}_{git_hash}"
    if any(immutable_dir.glob("*_masked_ippo_frontier.pth")):
        raise FileExistsError(
            f"{run_name}: {immutable_dir} already holds a protected checkpoint from an earlier run of this same "
            f"run_name at this same commit -- refusing to overwrite it. Use a different --run-name (e.g. add a "
            f"suffix) if this is intentionally a repeat run."
        )
    immutable_dir.mkdir(parents=True, exist_ok=True)
    hashes: Dict[str, str] = {}
    for kind in ("best", "last"):
        src = CHECKPOINTS_DIR / f"{kind}_masked_ippo_frontier.pth"
        if not src.exists():
            raise FileNotFoundError(f"{run_name}: expected {src} after training, not found")
        if src.stat().st_mtime < t0:
            # train.py only writes "best" on an eval update (total_updates < eval_interval never triggers one) and
            # writes "last" only at the very end -- either missing means this file is left over from a previous run,
            # not this one's actual output, and archiving it under this run's name would silently mislabel it
            raise RuntimeError(
                f"{run_name}: {src.name} was not modified during this run (mtime predates the training start) -- "
                f"refusing to archive a stale checkpoint under this run's name. Check total_updates >= eval_interval."
            )
        dst = immutable_dir / src.name
        tmp_dst = immutable_dir / f"{src.name}.partial"  # never matches "*_masked_ippo_frontier.pth" -- a crash
        # here leaves at most a ".partial" file, which nothing that looks for a checkpoint (this refusal glob
        # below, run_queue.py's candidate/complete checks, archive_run.py's own copy) ever mistakes for one
        shutil.copy2(src, tmp_dst)
        src_hash, dst_hash = _sha256(src), _sha256(tmp_dst)
        if src_hash != dst_hash:
            raise RuntimeError(f"{run_name}: hash mismatch copying {src} -> {tmp_dst} ({src_hash} != {dst_hash})")
        os.replace(tmp_dst, dst)  # atomic: dst only ever appears once tmp_dst is a fully copied, verified file
        hashes[kind] = dst_hash

    # train_started_at is taken before train.py is launched, so the run dir that produced these checkpoints is the
    # one whose config.json was written between it and the oldest checkpoint (run_queue.py pairs them that way)
    marker = {
        "run_name": run_name, "git_commit": git_hash, "sha256": hashes, "train_started_at": t0,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    marker_tmp = immutable_dir / "protected.json.tmp"
    marker_tmp.write_text(json.dumps(marker, indent=2), encoding="utf-8")
    os.replace(marker_tmp, immutable_dir / "protected.json")  # atomic: readers never see a half-written marker
    print(f"=== {run_name}: protected at {immutable_dir} ({elapsed:.0f}s) ===", flush=True)

    return {
        "run_name": run_name, "overrides": overrides, "git_commit": git_hash, "elapsed_s": elapsed,
        "immutable_dir": str(immutable_dir), "sha256": hashes, "log": log_note,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def run_grid(
    runs: List[Dict[str, Any]], out_dir: Path, python: str = sys.executable,
    stream: bool = False, dry_run: bool = False, skip_existing: bool = False,
) -> Path:
    """Run every ``{run_name, ...overrides}`` entry in ``runs`` through :func:`run_one`, appending each result to
    ``out_dir/campaign_manifest.jsonl``. Shared by the CLI (``main``, below) and a notebook cell (``stream=True``)
    so the grid-walking logic exists exactly once.

    ``skip_existing=True`` (a notebook re-run convenience, off by default so the CLI keeps its original strict
    behaviour) skips a ``run_name`` already protected at the current commit instead of letting :func:`run_one`
    raise ``FileExistsError`` -- so re-running the same cell after an interruption resumes instead of erroring on
    the runs that already finished. Returns the manifest path.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "campaign_manifest.jsonl"
    git_hash = git_short_hash()
    with manifest_path.open("a", encoding="utf-8") as manifest:
        for entry in runs:
            entry = dict(entry)
            run_name = entry.pop("run_name")
            if skip_existing and not dry_run and (CAMPAIGN_DIR / f"{run_name}_{git_hash}").exists():
                print(f"{run_name}: already protected at this commit -- skipping", flush=True)
                continue
            record = run_one(run_name, entry, out_dir, python=python, stream=stream, dry_run=dry_run)
            if record is None:
                continue  # dry run
            manifest.write(json.dumps(record) + "\n")
            manifest.flush()
    return manifest_path


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--grid", default=None, help="JSON file: a list of {run_name, ...train.py overrides} objects")
    parser.add_argument("--run-name", default=None, help="single-run mode: this run's name")
    parser.add_argument("--out-dir", default="results/campaign")
    parser.add_argument("--python", default=sys.executable)
    args, unknown = parser.parse_known_args(argv)

    out_dir = Path(args.out_dir)

    if args.grid:
        runs = json.loads(Path(args.grid).read_text(encoding="utf-8"))
    elif args.run_name:
        # single-run mode: every unknown --flag[=value]/--flag value pair becomes a train.py override
        overrides: Dict[str, Any] = {}
        i = 0
        while i < len(unknown):
            flag = unknown[i].lstrip("-")
            if "=" in flag:
                key, value = flag.split("=", 1)
                overrides[key] = value
                i += 1
            elif i + 1 < len(unknown) and not unknown[i + 1].startswith("--"):
                overrides[flag] = unknown[i + 1]
                i += 2
            else:
                overrides[flag] = True
                i += 1
        runs = [{"run_name": args.run_name, **overrides}]
    else:
        parser.error("give either --grid <file.json> or --run-name (with train.py overrides)")

    manifest_path = run_grid(runs, out_dir, python=args.python)
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
