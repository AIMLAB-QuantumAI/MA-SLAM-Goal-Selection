"""Validate a prepared run by default. --train is required to start learning."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
os.environ.setdefault('PYTHONDONTWRITEBYTECODE', '1')

from sim2d.external_training import launch_prepared_run, validate_prepared_run


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', required=True, type=Path)
    parser.add_argument('--train', action='store_true', help='Explicitly start a NEW isolated training run')
    args = parser.parse_args(argv)
    if args.train:
        launch_prepared_run(args.run_dir)
    else:
        cfg = validate_prepared_run(args.run_dir)
        print(f'READY (training not started): {cfg.map_manifest}')


if __name__ == '__main__': main()
