"""Write the link-degradation table rows (TASK-188) into the TMC manuscript.

Runs scripts/comm_stress_table.py on an analysis.json and replaces the block between %%DEGRADATION_ROWS_BEGIN%% and
%%DEGRADATION_ROWS_END%% in the manuscript. Never edit those rows by hand.

Usage: python scripts/tmc_fill_degradation_rows.py [ANALYSIS_JSON]
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEX = ROOT.parents[1] / "publications/TMC_INIT_MA_SLAM_Goal_Selection__Heonseong_Lee_/TMC_INIT_main.tex"
DEFAULT = ROOT / "results/active_exploration/posttraining/TASK188_comm_stress_20261117/analysis.json"


def main():
    analysis = sys.argv[1] if len(sys.argv) > 1 else str(DEFAULT)
    rows = subprocess.run([sys.executable, str(ROOT / "scripts/comm_stress_table.py"), "--analysis", analysis],
                          capture_output=True, text=True, check=True).stdout.strip()
    t = TEX.read_text(encoding="utf-8")
    block = "%%DEGRADATION_ROWS_BEGIN%%\n" + rows + "\n%%DEGRADATION_ROWS_END%%"
    new, n = re.subn(r"%%DEGRADATION_ROWS_BEGIN%%.*?%%DEGRADATION_ROWS_END%%", lambda m: block, t, flags=re.S)
    if n != 1:
        raise SystemExit("marker block not found exactly once")
    TEX.write_text(new, encoding="utf-8", newline="\n")
    print(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
