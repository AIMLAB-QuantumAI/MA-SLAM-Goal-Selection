"""Checkpoint-protected train.py runner (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md section 0 hard
rule).

``train.py`` always writes to the fixed ``checkpoints/{best,last}_masked_ippo_frontier.pth`` regardless of
``--run-name``, so running several configurations back to back -- even strictly sequentially, never concurrently --
means each run overwrites the previous run's checkpoint before anyone gets to look at it. This script closes that
gap for every run it launches:

  1. ``backup_checkpoints()`` immediately before the run (protects whatever was already there).
  2. Runs ``train.py`` to completion (subprocess, stdout/stderr teed to a log file).
  3. Copies ``checkpoints/{best,last}_masked_ippo_frontier.pth`` to the immutable path
     ``checkpoints/campaign/<run_name>_<git_short_hash>/{best,last}_masked_ippo_frontier.pth`` and hash-verifies the
     copy against the source before moving on.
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


def _git_short_hash() -> str:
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


def run_one(run_name: str, overrides: Dict[str, Any], out_dir: Path, python: str = sys.executable) -> Dict[str, Any]:
    print(f"=== {run_name}: backup_checkpoints() ===", flush=True)
    backup_checkpoints(enabled=True, dry_run=False)

    args = _train_args(run_name, overrides)
    log_path = out_dir / f"{run_name}.log"
    print(f"=== {run_name}: python train.py {' '.join(args)} (log: {log_path}) ===", flush=True)
    t0 = time.time()
    with log_path.open("w", encoding="utf-8") as log_f:
        proc = subprocess.run([python, str(ROOT / "train.py"), *args], cwd=ROOT, stdout=log_f, stderr=subprocess.STDOUT)
    elapsed = time.time() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"{run_name}: train.py exited {proc.returncode}; see {log_path}")

    git_hash = _git_short_hash()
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
        shutil.copy2(src, dst)
        src_hash, dst_hash = _sha256(src), _sha256(dst)
        if src_hash != dst_hash:
            raise RuntimeError(f"{run_name}: hash mismatch copying {src} -> {dst} ({src_hash} != {dst_hash})")
        hashes[kind] = dst_hash
    print(f"=== {run_name}: protected at {immutable_dir} ({elapsed:.0f}s) ===", flush=True)

    return {
        "run_name": run_name, "overrides": overrides, "git_commit": git_hash, "elapsed_s": elapsed,
        "immutable_dir": str(immutable_dir), "sha256": hashes, "log": str(log_path),
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--grid", default=None, help="JSON file: a list of {run_name, ...train.py overrides} objects")
    parser.add_argument("--run-name", default=None, help="single-run mode: this run's name")
    parser.add_argument("--out-dir", default="results/campaign")
    parser.add_argument("--python", default=sys.executable)
    args, unknown = parser.parse_known_args(argv)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "campaign_manifest.jsonl"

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

    with manifest_path.open("a", encoding="utf-8") as manifest:
        for entry in runs:
            entry = dict(entry)
            run_name = entry.pop("run_name")
            record = run_one(run_name, entry, out_dir, python=args.python)
            manifest.write(json.dumps(record) + "\n")
            manifest.flush()

    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()
