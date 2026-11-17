"""TMC manuscript integrity checks (moved from the TASK-187/188 scratch tools).

1. Every number inside \\expl{...} must round-match a number in the claims ledger (absolute values; a
   percentage may be stored as a fraction and vice versa).
2. Abstract word count (IEEE guidance 150-250 words; \\pending{} counts as one word).
3. Remaining \\pending{...} markers and \\tbd cells.

Usage: python scripts/tmc_manuscript_check.py [--tex PATH] [--ledger PATH]
"""
from __future__ import annotations

import argparse
import re
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEX = ROOT.parents[1] / "publications/TMC_INIT_MA_SLAM_Goal_Selection__Heonseong_Lee_/TMC_INIT_main.tex"
DEFAULT_LEDGER = ROOT / "docs/research/manuscript/20261114_tmc_claims_ledger.md"


def check_numbers(tex: str, ledger: str):
    nums = [abs(Decimal(x)) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?", ledger.replace(",", ""))]
    spans = re.findall(r"\\expl\{((?:[^{}]|\{[^{}]*\})*)\}", tex)
    checked, failed = 0, []
    for s in spans:
        for raw in re.findall(r"\d+(?:\.\d+)?", s.replace("{,}", "").replace(",", "")):
            v = Decimal(raw)
            dec = -v.as_tuple().exponent if "." in raw else 0
            half = Decimal(1).scaleb(-dec) / 2
            ok = any(abs(v - n) <= half for n in nums) or \
                any(abs(v / 100 - n) <= half / 100 for n in nums) or \
                any(abs(v * 100 - n) <= half * 100 for n in nums)
            checked += 1
            if not ok:
                failed.append((raw, s[:60]))
    return checked, failed


def abstract_words(tex: str) -> int:
    ab = tex[tex.find("\\begin{abstract}") + 16:tex.find("\\end{abstract}")]
    ab = re.sub(r"\\pending\{[^}]*\}", "X", ab)
    ab = re.sub(r"\\expl\{([^}]*)\}", r"\1", ab)
    return len(ab.split())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tex", default=str(DEFAULT_TEX))
    ap.add_argument("--ledger", default=str(DEFAULT_LEDGER))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    tex = Path(a.tex).read_text(encoding="utf-8")
    ledger = Path(a.ledger).read_text(encoding="utf-8")
    checked, failed = check_numbers(tex, ledger)
    print(f"expl numbers checked: {checked}, without ledger match: {len(failed)}")
    for raw, ctx in failed:
        print(f"   {raw:10s} in {ctx}")
    print(f"abstract words: {abstract_words(tex)}")
    pend = re.findall(r"\\pending\{([^}]*)\}", tex)
    print(f"pending markers: {len(pend)}")
    for p in pend:
        print("   ", p[:80])
    print(f"tbd cells (excluding the macro definition): {max(0, tex.count(chr(92) + 'tbd') - 1)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
