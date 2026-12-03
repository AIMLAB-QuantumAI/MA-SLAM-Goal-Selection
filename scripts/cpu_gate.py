"""Hold CPU-heavy MA-SLAM steps while another project's CPU work is running.

The QuantumSelective (TNNLS) study runs on CPU, and the two must not overlap (instruction of
2026-11-12). Only Python processes outside this process's own tree are considered, and a step is
held while either is true over a sampling window:

(a) an *associated* Python process -- its command line mentions a watched signature
    (``quantumselective``, ``tnnls``) or its working directory is inside a watched project root --
    uses at least ``ASSOCIATED_CPU_PERCENT`` of one core. The working-directory test is what
    catches a Jupyter kernel or ``python scripts/...`` launched with a relative path, whose command
    line does not name the project.
(b) any other Python process uses at least ``OTHER_CPU_PERCENT`` (about one saturated core): a
    coarse, deliberately conservative fallback for work launched in a way (a) cannot see.

Why CPU use and not mere presence: on 2026-11-12 the TNNLS session was open and editing review
documents, with short analysis scripts in between. Holding on presence would block for the whole
session; holding on CPU use blocks exactly while its computation runs.

Watched roots default to ``C:\\AIMLAB\\projects\\QuantumSelective`` and can be replaced with the
``MASLAM_CPU_GATE_ROOTS`` environment variable (``os.pathsep``-separated). Nothing here kills or
throttles anything; it only waits.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import psutil

SIGNATURES = ("quantumselective", "tnnls")
DEFAULT_ROOTS = (r"C:\AIMLAB\projects\QuantumSelective",)
ASSOCIATED_CPU_PERCENT = 25.0   # psutil cpu_percent is per core: 100 = one full core
OTHER_CPU_PERCENT = 80.0        # a saturated core measures 97-99.9 %, so exactly 100 would miss it
SAMPLE_SECONDS = 30.0
POLL_SECONDS = 300.0


def watched_roots() -> list[Path]:
    raw = os.environ.get("MASLAM_CPU_GATE_ROOTS")
    roots = raw.split(os.pathsep) if raw else DEFAULT_ROOTS
    return [Path(r).resolve() for r in roots if r.strip()]


def _own_tree() -> set[int]:
    me = psutil.Process()
    pids = {me.pid}
    try:
        pids |= {p.pid for p in me.parents()}
        pids |= {p.pid for p in me.children(recursive=True)}
    except psutil.Error:
        pass
    return pids


def _inside(path: Path, roots: list[Path]) -> bool:
    for root in roots:
        try:
            path.relative_to(root)
            return True
        except ValueError:
            continue
    return False


# MA-SLAM's own evaluation jobs (TASK-188). The gate exists to keep MA-SLAM work off the CPU while
# QuantumSelective (TNNLS) computes; these jobs belong to the same overnight study as the axis-E driver and
# yield to TNNLS themselves (comm_stress_campaign / axis_e_measure_ahead suspend their workers), so they must
# not hold the axis-E driver as if they were unknown load. Assembled at runtime so no process matches itself.
OWN_JOB_MARKERS = ("comm_stress_" + "eval.py", "comm_stress_" + "campaign.py", "axis_e_measure_" + "ahead.py")


def _own_project_job(proc: psutil.Process) -> bool:
    cmd = " ".join(proc.info.get("cmdline") or [])
    return any(m in cmd for m in OWN_JOB_MARKERS)


def _association(proc: psutil.Process, roots: list[Path]) -> str | None:
    """Why this process belongs to the watched project, or None."""
    cmd = " ".join(proc.info.get("cmdline") or []).lower()
    hit = next((s for s in SIGNATURES if s in cmd), None)
    if hit:
        return f"command mentions {hit!r}"
    try:
        cwd = Path(proc.cwd()).resolve()
    except (psutil.AccessDenied, psutil.ZombieProcess, psutil.NoSuchProcess, OSError):
        return None
    return f"working directory {cwd}" if _inside(cwd, roots) else None


def busy_reasons(sample_seconds: float = SAMPLE_SECONDS) -> list[str]:
    """Why the CPU is not free right now; an empty list means free."""
    own = _own_tree()
    roots = watched_roots()
    watched: list[tuple[psutil.Process, str | None]] = []
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        if proc.pid in own or "python" not in (proc.info.get("name") or "").lower():
            continue
        try:
            assoc = _association(proc, roots)
            proc.cpu_percent(None)  # prime the per-process counter
            watched.append((proc, assoc))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    if not watched:
        return []
    time.sleep(sample_seconds)
    reasons: list[str] = []
    for proc, assoc in watched:
        try:
            pct = proc.cpu_percent(None)
            limit = ASSOCIATED_CPU_PERCENT if assoc else OTHER_CPU_PERCENT
            if not assoc and _own_project_job(proc):
                continue
            if pct >= limit:
                cmd = " ".join(proc.cmdline())
                why = assoc or "unassociated python"
                reasons.append(f"pid {proc.pid} ({why}) at {pct:.0f}% of a core: {cmd[:120]}")
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return reasons


def wait_until_free(log=print, poll_seconds: float = POLL_SECONDS, max_wait_seconds: float | None = None,
                    label: str = "") -> dict:
    """Block until ``busy_reasons`` is empty. Returns how long it waited and the last reasons seen."""
    tag = f"[cpu_gate{':' + label if label else ''}]"
    start = time.time()
    checks = 0
    last: list[str] = []
    while True:
        checks += 1
        reasons = busy_reasons()
        if not reasons:
            waited = time.time() - start
            if checks > 1:
                log(f"{tag} free after {waited / 60:.1f} min")
            return {"waited_seconds": waited, "checks": checks, "last_reasons": last}
        last = reasons
        log(f"{tag} held ({len(reasons)}): " + " | ".join(reasons[:3]))
        if max_wait_seconds is not None and time.time() - start > max_wait_seconds:
            return {"waited_seconds": time.time() - start, "checks": checks, "last_reasons": last,
                    "timed_out": True}
        time.sleep(poll_seconds)


if __name__ == "__main__":
    found = busy_reasons()
    print("FREE" if not found else "BUSY")
    for r in found:
        print("  " + r)
