"""One name per training run, shared by ``logs/``, ``model/`` and ``outputs/``.

``<YYYYMMDD>_<HHMMSS>_<W>x<H>_<N>agents[_<run_name>]`` -- the training start time first, so every folder lists runs in
training order, then the map size and agent count, then the run name unless it is train.py's default
(``masked_ippo_frontier``). The same run gets the same name in all three folders:

    logs/<name>/train.log            train.py's log (written while training)
    model/<name>/                    archived checkpoints + config.json + manifest.json (scripts/archive_run.py)
    outputs/<name>/                  plots and tables made by notebooks/02_analyze_visualize.ipynb

``runs/<run_name>_<YYYYMMDD>_<HHMMSS>/`` (metrics) keeps train.py's original layout; :func:`name_for_run_dir` maps a
run directory to its name.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping, Optional, Tuple

DEFAULT_RUN_NAME = "masked_ippo_frontier"
_DEFAULT_MAP = (50, 30)
_RUN_DIR_RE = re.compile(r"^(?P<run_name>.+)_(?P<date>\d{8})_(?P<time>\d{6})$")


def map_size(cfg: Mapping[str, Any]) -> Tuple[int, int]:
    """``(width, height)`` of the run's map. A config that kept the default 50x30 while asking for more than one tile
    means "derive it from the tiles" (train.py's ``resolved_map_size``)."""
    width, height = int(cfg.get("map_width", _DEFAULT_MAP[0])), int(cfg.get("map_height", _DEFAULT_MAP[1]))
    tiles = (int(cfg.get("map_tiles_x", 1) or 1), int(cfg.get("map_tiles_y", 1) or 1))
    if tiles != (1, 1) and (width, height) == _DEFAULT_MAP:
        from sim2d.maps import tiled_shape

        height, width = tiled_shape(tiles)
    return width, height


def run_name_for(timestamp: str, cfg: Mapping[str, Any], run_name: Optional[str] = None) -> str:
    """``<timestamp>_<W>x<H>_<N>agents[_<run_name>]``; ``timestamp`` is ``YYYYMMDD_HHMMSS``."""
    if not re.fullmatch(r"\d{8}_\d{6}", timestamp):
        raise ValueError(f"timestamp must look like YYYYMMDD_HHMMSS, got {timestamp!r}")
    width, height = map_size(cfg)
    name = f"{timestamp}_{width}x{height}_{int(cfg.get('num_agents', 4))}agents"
    run_name = cfg.get("run_name") if run_name is None else run_name
    if run_name and run_name != DEFAULT_RUN_NAME:
        name += f"_{run_name}"
    return name


def split_run_dir(name: str) -> Optional[Tuple[str, str]]:
    """``(run_name, timestamp)`` from a ``runs/<run_name>_<YYYYMMDD>_<HHMMSS>`` directory name, else ``None``."""
    m = _RUN_DIR_RE.match(name)
    return (m["run_name"], f"{m['date']}_{m['time']}") if m else None


def name_for_run_dir(run_dir: Path) -> str:
    """The shared name of the run that wrote ``runs/<run_name>_<timestamp>/`` (reads its ``config.json``)."""
    run_dir = Path(run_dir)
    parts = split_run_dir(run_dir.name)
    if parts is None:
        raise ValueError(f"{run_dir.name!r} is not a train.py run directory name (<run_name>_<YYYYMMDD>_<HHMMSS>)")
    run_name, timestamp = parts
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    return run_name_for(timestamp, cfg, run_name)
