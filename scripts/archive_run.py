"""Archive a single train.py run into a permanent, named home so it survives the next run.

``train.py`` always writes checkpoints to the fixed ``checkpoints/best_masked_ippo_frontier.pth`` /
``last_masked_ippo_frontier.pth`` (regardless of ``--run-name``), so starting a new run overwrites them.
``scripts/run_campaign.py`` solves this for an automated grid of runs; this script solves the same
problem for a single ad-hoc run finished by hand in ``notebooks/01_train_2d_ippo.ipynb`` section 12,
where the user wants to keep the result before trying a different configuration.

Copies ``checkpoints/{best,last}_masked_ippo_frontier.pth`` and that run's ``config.json`` into
``model/<label>_<git_short_hash>/``, hash-verifies the copies, and writes a ``manifest.json`` there
recording enough to reproduce the run (config, git commit, source run/log paths). The run's own
``runs/<run>/`` (metrics) and ``logs/<run>_<timestamp>.log`` (human-readable log) already exist on disk
by the time a run finishes -- this script does not move or duplicate them, only points to them.

    python scripts/archive_run.py --run masked_ippo_frontier_20260929_144534
    python scripts/archive_run.py --run masked_ippo_frontier_20260929_144534 --label large4_5x5_v2_seed7_2000upd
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

RUNS_DIR = ROOT / "runs"
LOGS_DIR = ROOT / "logs"
CHECKPOINTS_DIR = ROOT / "checkpoints"
MODEL_DIR = ROOT / "model"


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


def _rel_or_abs(path: Path) -> str:
    """``path`` relative to the repo root when it is actually under it, else the absolute path (e.g. a test's
    tmp_path fixture, or a run archived from a different checkout)."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def latest_run_dir() -> Path:
    """The most recently modified ``runs/*/config.json``'s parent -- what "the run that just finished" means
    when the caller does not name one explicitly."""
    candidates = list(RUNS_DIR.glob("*/config.json"))
    if not candidates:
        raise FileNotFoundError(f"no run directories with a config.json under {RUNS_DIR}")
    return max(candidates, key=lambda p: p.stat().st_mtime).parent


def default_label(cfg: Dict[str, Any]) -> str:
    """A short, descriptive name from the run's config -- not unique on its own (the git hash suffix is what
    makes the destination directory unique; two runs at the same config and commit will collide on purpose,
    same as run_campaign.py's protection, so a repeat archive attempt fails loudly instead of overwriting)."""
    tiles = f"{cfg.get('map_tiles_x', 1)}x{cfg.get('map_tiles_y', 1)}"
    parts = [
        cfg.get("obs_mode", "map"),
        tiles,
        f"n{cfg.get('num_agents', '?')}",
        cfg.get("reward_preset", "legacy"),
        f"seed{cfg.get('seed', '?')}",
        f"{cfg.get('total_updates', '?')}upd",
    ]
    return "_".join(str(p) for p in parts)


def archive_run(run_dir: Path, label: Optional[str] = None, model_dir: Path = MODEL_DIR,
                checkpoints_dir: Optional[Path] = None) -> Dict[str, Any]:
    """``checkpoints_dir`` defaults to the live ``checkpoints/`` alias; ``run_queue.py`` passes the run's immutable
    ``checkpoints/campaign/<run>_<hash>/`` copy instead, which cannot have been overwritten by a later run."""
    run_dir = Path(run_dir)
    checkpoints_dir = Path(checkpoints_dir) if checkpoints_dir is not None else CHECKPOINTS_DIR
    config_path = run_dir / "config.json"
    if not config_path.exists():
        raise FileNotFoundError(f"{config_path} not found -- is {run_dir} a real runs/<name>/ directory?")
    cfg = json.loads(config_path.read_text(encoding="utf-8"))

    label = label or default_label(cfg)
    git_hash = git_short_hash()
    dest = model_dir / f"{label}_{git_hash}"
    if dest.exists():
        raise FileExistsError(
            f"{dest} already exists -- refusing to overwrite an existing archive. Pass a different --label if "
            f"this is intentionally a second archive of a run at the same config and commit."
        )

    run_start = config_path.stat().st_mtime  # config.json is written once, at the very start of train()
    hashes: Dict[str, str] = {}
    copied: List[str] = []
    dest.mkdir(parents=True)
    try:
        for kind in ("best", "last"):
            src = checkpoints_dir / f"{kind}_masked_ippo_frontier.pth"
            if not src.exists():
                continue  # "last" is only written if the run completed all its updates (train.py)
            if src.stat().st_mtime < run_start:
                raise RuntimeError(
                    f"{src.name} predates {run_dir.name}'s start ({time.ctime(run_start)}) -- it is leftover "
                    f"from an earlier run, not this one's output. Refusing to archive it under this label."
                )
            dst = dest / src.name
            shutil.copy2(src, dst)
            src_hash, dst_hash = _sha256(src), _sha256(dst)
            if src_hash != dst_hash:
                raise RuntimeError(f"hash mismatch copying {src} -> {dst} ({src_hash} != {dst_hash})")
            hashes[kind] = dst_hash
            copied.append(kind)
        if not copied:
            raise FileNotFoundError(
                f"neither best_*.pth nor last_*.pth exists under {checkpoints_dir}, or both predate this run"
            )
        shutil.copy2(config_path, dest / "config.json")

        log_candidates = sorted(LOGS_DIR.glob(f"{run_dir.name}.log"))
        log_path = _rel_or_abs(log_candidates[0]) if log_candidates else None

        manifest = {
            "label": label, "git_commit": git_hash, "source_run_dir": _rel_or_abs(run_dir),
            "source_log": log_path, "checkpoints_archived": copied, "sha256": hashes, "config": cfg,
            "archived_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        (dest / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)  # do not leave a half-populated archive directory behind
        raise
    return manifest


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", default=None, help="runs/<NAME> directory name (default: most recently modified)")
    parser.add_argument("--label", default=None, help="destination name under model/ (default: derived from config)")
    args = parser.parse_args(argv)

    run_dir = (RUNS_DIR / args.run) if args.run else latest_run_dir()
    manifest = archive_run(run_dir, label=args.label)
    dest = MODEL_DIR / f"{manifest['label']}_{manifest['git_commit']}"
    print(f"Archived {manifest['checkpoints_archived']} to {dest}")
    print(f"Manifest: {dest / 'manifest.json'}")
    if manifest["source_log"]:
        print(f"Log: {manifest['source_log']}")
    else:
        print(f"Log: not found under {LOGS_DIR} for run {run_dir.name} (expected {run_dir.name}.log)")


if __name__ == "__main__":
    main()
