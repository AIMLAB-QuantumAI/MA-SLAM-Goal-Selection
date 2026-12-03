"""pytest setup: import the root packages and keep numba from taking every core of a shared machine."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("NUMBA_NUM_THREADS", "6")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
