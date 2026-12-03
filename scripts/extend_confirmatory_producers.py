"""Extend `confirmatory_producers.json` to the 7-seed sample, provably without disturbing it.

Appendix B.4 step 2 needs the four expansion seeds (31/37/41/43) registered as producers for
both arms before the gate-3 re-run. That file currently pins the six producers the 3-seed
calibration used, and `R_val` = 0.4202 was computed from exactly those directories -- so an
edit that silently repointed any of them would invalidate an already-recorded result.

Hence the guard: producer selection is re-derived from scratch via
`scripts/producer_admissibility.collect` (finished > has-best-checkpoint > most recent, legacy
pre-`exploration_mechanism` runs excluded), and the six existing entries must come back
byte-identical. Any mismatch aborts without writing. Entries are only ever added.

Seeds whose training has not finished are reported as pending and skipped; re-run after the
`none` arm completes.

    python scripts/extend_confirmatory_producers.py            # dry run, prints the diff
    python scripts/extend_confirmatory_producers.py --apply    # write it
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.producer_admissibility import collect, CAMPAIGN_ROOT, NOT_FINISHED  # noqa: E402

TARGET = ROOT / "runs/active_exploration/confirmatory_producers.json"
ARMS = ("none", "ensemble_ucb")
SEEDS = (7, 13, 29, 31, 37, 41, 43)   # Appendix B.2


def derive() -> tuple[dict, list[str]]:
    """Map `<mechanism>_s<seed>` -> run id for every finished producer; also list the pending."""
    rows = {(r["mechanism"], r["seed"]): r for r in collect(CAMPAIGN_ROOT)}
    found, pending = {}, []
    for arm in ARMS:
        for seed in SEEDS:
            key = "%s_s%d" % (arm, seed)
            row = rows.get((arm, seed))
            if row is None or row["verdict"] == NOT_FINISHED:
                pending.append(key)
            else:
                found[key] = row["run"]
    return found, pending


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="write the file (default: dry run)")
    args = ap.parse_args()

    existing = json.loads(TARGET.read_text(encoding="utf-8")) if TARGET.is_file() else {}
    derived, pending = derive()

    # Guard: every entry the recorded calibration used must be re-derived unchanged.
    drift = {k: (v, derived.get(k)) for k, v in existing.items() if derived.get(k) != v}
    if drift:
        print("ABORT -- re-derivation does not reproduce the registered producers:")
        for k, (was, now) in sorted(drift.items()):
            print("  %-20s registered=%s  re-derived=%s" % (k, was, now))
        print("\nR_val = 0.4202 was computed from the registered directories. Resolve this")
        print("before touching the file; do not overwrite a recorded producer.")
        return 2
    print("guard OK: all %d registered producers re-derived unchanged" % len(existing))

    additions = {k: v for k, v in derived.items() if k not in existing}
    print("\nadditions (%d):" % len(additions))
    for k, v in sorted(additions.items()):
        print("  + %-20s %s" % (k, v))
    print("\npending -- training not finished (%d):" % len(pending))
    for k in sorted(pending):
        print("  . %s" % k)

    if not additions:
        print("\nnothing to add.")
        return 0
    if not args.apply:
        print("\ndry run; pass --apply to write %s" % TARGET.name)
        return 0

    merged = dict(existing)
    merged.update(additions)
    TARGET.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\nwrote %s (%d producers)" % (TARGET.name, len(merged)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
