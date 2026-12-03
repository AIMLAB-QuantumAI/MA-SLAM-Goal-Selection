"""Resume the seed-expansion campaign for the `none` arm only.

`run_seed_expansion.py` finished the `ensemble_ucb` arm (seeds 31/37/41/43, all
COMPLETE_CONFIRMED) but its poll loop compared `read_campaign()["state"]` -- a dict --
against the string "COMPLETE", so it never advanced to the second mechanism and span on an
already-finished campaign until it was stopped. The comparison is fixed in that module now;
this launcher reuses the fixed `_run_campaign` for the remaining arm without re-running the
four `ensemble_ucb` producers that already completed.

Seeds and every training option are unchanged, so the `none` runs stay paired with the
`ensemble_ucb` runs exactly as pre-registration Appendix B.2 requires.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim2d import iotj_training as old  # noqa: E402
from scripts import run_seed_expansion as expansion  # noqa: E402


def main():
    # Carry the finished ensemble_ucb record forward so the state file keeps both arms.
    state = json.loads(expansion.STATE_PATH.read_text(encoding="utf-8"))
    state.pop("final_state", None)
    state.pop("finished_at", None)
    state["resumed_at"] = old._now()
    state["resume_note"] = (
        "ensemble_ucb arm already COMPLETE (seeds 31/37/41/43); resuming the `none` arm only "
        "after fixing the dict-vs-string poll comparison in run_seed_expansion._run_campaign"
    )

    ok = expansion._run_campaign("none", state)
    state["progress"] = "none done"
    state["final_state"] = "ALL_DONE" if ok else "SOME_FAILED"
    state["finished_at"] = old._now()
    expansion._write_state(state)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
