#!/usr/bin/env python3
"""agent_snapshot.py -- workspace snapshot / ownership audit for a git-free repo.

This repository deliberately does NOT use git (user decision). Several Claude Code
agents (TERRA / ENVOY / PILOT / SCRIBE) write files in parallel. Without a VCS the
biggest risk is not "cannot roll back" but "agent A silently edited a file that
agent B owns and nobody notices". `docs/agents/AGENT_ROSTER.md` already defines an
exclusive write-ownership map, so a manifest of content hashes + an ownership
cross-check can detect that automatically.

Owner: BOOTSTRAP. TERRA/ENVOY/PILOT/SCRIBE may EXECUTE this tool but must NOT modify it.

Design constraints (hard):
  * stdlib only -- no torch / numpy / any third-party import.
  * stdout is ASCII only (this machine's console is cp949 / Korean Windows).
  * read-only: `capture` and `diff` never write outside their own snapshot/--json
    outputs; `backup` only copies into a brand new timestamped directory. This tool
    NEVER deletes or edits an existing file.
  * `environment/**` is an immutable vendor tree verified separately; if any path
    under `environment/` ever enters the TRACKED set this tool raises immediately.

Commands:
  capture --label <name>
      Hash the TRACKED tree and write docs/agents/snapshots/<UTC>_<label>.json.
  diff --before <a.json> --after <b.json> [--role R] [--json <p>]
      Report ADDED / MODIFIED / DELETED (a git-diff-stat replacement). With --role,
      cross-check changed files against that role's ownership globs and exit 2 if any
      file changed outside ownership (OWNERSHIP VIOLATION).
  diff --against-latest [--role R] [--json <p>]
      Use the newest snapshot as "before" and hash the live tree as "after".
  backup --label <name>
      Copy the TRACKED tree to backups/<UTC>_<label>/, verify count+bytes+hashes,
      and write a manifest alongside it. Never touches existing backups.

Snapshot JSON schema ("agent-snapshot-v1"):
  {"schema": "agent-snapshot-v1", "label": ..., "timestamp_utc": ...,
   "file_count": ..., "total_bytes": ...,
   "files": {"<relpath>": {"sha256": ..., "size": ..., "mtime": ...}}}
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

SCHEMA = "agent-snapshot-v1"

# --------------------------------------------------------------------------- #
# TRACKED / EXCLUDED definition (see module docstring and AGENT task spec).
# --------------------------------------------------------------------------- #

# Directory subtrees included in the tracked set (repo-root-relative, posix).
TRACKED_DIRS = [
    "isaac_marl/isaac_marl",
    "isaac_marl/tools",
    "isaac_marl/tests",
    "isaac_marl/scripts",
    "isaac_marl/configs",
    "docs/agents",
    "docs/research",
    "docs/vendor",
    "docs/figures",
]

# Explicit single files included in the tracked set.
TRACKED_FILES = [
    "CLAUDE.md",
    "AGENTS.md",
    "docs/legacy/work-summary.md",
]

# Repo-root-level python scripts (env.py, train.py, model.py, ...). Non-recursive.
TRACKED_ROOT_GLOB = "*.py"

# First path component that must NEVER be tracked -- raises a hard error if seen.
FORBIDDEN_TOP = "environment"

# Top-level directories that are always excluded (runtime outputs / vendor / this
# tool's own backup store). `backups` and the snapshot store are excluded so the
# tool never tracks its own metadata (that keeps `diff --against-latest` at 0 right
# after a capture).
EXCLUDED_TOP_DIRS = {
    "runs",
    "results",
    "checkpoints",
    "logs",
    "visualizations",
    "analysis_outputs",
    "deploy",
    "backups",
}

# Directory *name* excluded anywhere in the tree.
EXCLUDED_DIR_NAMES = {"__pycache__"}

# Subtrees excluded even though they live under a TRACKED_DIR. These are the tool's
# own outputs -- tracking them would make every capture perturb the tracked set.
EXCLUDED_SUBTREES = [
    "docs/agents/snapshots",
]

# File extensions excluded (lowercased). `.usd*` is handled by a prefix check.
EXCLUDED_EXTS = {".pyc", ".png", ".gif", ".mp4", ".pt", ".pth"}


class EnvironmentTrackedError(RuntimeError):
    """Raised if any path under environment/ would enter the tracked set."""


class OwnershipParseError(RuntimeError):
    """Raised when a role's ownership globs cannot be parsed from the roster."""


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #

def repo_root() -> Path:
    """Repo root = two levels up from isaac_marl/tools/agent_snapshot.py."""
    return Path(__file__).resolve().parents[2]


def utc_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def utc_stamp(dt: datetime.datetime) -> str:
    return dt.strftime("%Y%m%d-%H%M%S")


def utc_iso(dt: datetime.datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def safe_label(label: str) -> str:
    """Filesystem-safe label for use in file/dir names."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", label).strip("._-")
    return cleaned or "unlabeled"


def is_usd(name: str) -> bool:
    lower = name.lower()
    return lower.endswith((".usd", ".usda", ".usdc", ".usdz"))


def assert_not_environment(rel_posix: str) -> None:
    if rel_posix == FORBIDDEN_TOP or rel_posix.split("/", 1)[0] == FORBIDDEN_TOP:
        raise EnvironmentTrackedError(
            "SAFETY: refusing to track a path under '%s/': %s" % (FORBIDDEN_TOP, rel_posix)
        )


def is_excluded_subtree(rel_posix: str) -> bool:
    for sub in EXCLUDED_SUBTREES:
        if rel_posix == sub or rel_posix.startswith(sub + "/"):
            return True
    return False


def is_excluded_file(rel_posix: str) -> bool:
    parts = rel_posix.split("/")
    top = parts[0]
    if top in EXCLUDED_TOP_DIRS:
        return True
    if any(p in EXCLUDED_DIR_NAMES for p in parts):
        return True
    if is_excluded_subtree(rel_posix):
        return True
    name = parts[-1]
    ext = os.path.splitext(name)[1].lower()
    if ext in EXCLUDED_EXTS:
        return True
    if is_usd(name):
        return True
    return False


def _validate_config() -> None:
    """Fail loudly if the tracked config were ever pointed at the vendor tree."""
    for d in TRACKED_DIRS + TRACKED_FILES:
        assert_not_environment(d.replace("\\", "/"))


# --------------------------------------------------------------------------- #
# Enumeration + hashing
# --------------------------------------------------------------------------- #

def enumerate_tracked(root: Path) -> "dict[str, Path]":
    """Return {relpath_posix: absolute Path} for every tracked file under root."""
    _validate_config()
    found: "dict[str, Path]" = {}

    for d in TRACKED_DIRS:
        base = (root / d)
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dp = Path(dirpath)
            rel_dir = dp.resolve().relative_to(root).as_posix()
            # Prune excluded / metadata directories for correctness + speed.
            kept = []
            for dn in dirnames:
                sub_rel = (rel_dir + "/" + dn) if rel_dir != "." else dn
                if dn in EXCLUDED_DIR_NAMES or is_excluded_subtree(sub_rel):
                    continue
                kept.append(dn)
            dirnames[:] = kept
            for fn in filenames:
                rel = ((rel_dir + "/" + fn) if rel_dir != "." else fn)
                assert_not_environment(rel)
                if is_excluded_file(rel):
                    continue
                found[rel] = dp / fn

    for f in TRACKED_FILES:
        p = root / f
        rel = Path(f).as_posix()
        assert_not_environment(rel)
        if p.is_file() and not is_excluded_file(rel):
            found[rel] = p

    for p in sorted(root.glob(TRACKED_ROOT_GLOB)):
        if p.is_file():
            rel = p.name
            assert_not_environment(rel)
            if not is_excluded_file(rel):
                found[rel] = p

    return found


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(root: Path) -> "tuple[dict, int]":
    """Return ({relpath: {sha256,size,mtime}}, total_bytes) for the live tree."""
    files: "dict" = {}
    total = 0
    for rel, path in sorted(enumerate_tracked(root).items()):
        st = path.stat()
        files[rel] = {
            "sha256": sha256_of(path),
            "size": st.st_size,
            "mtime": round(st.st_mtime, 3),
        }
        total += st.st_size
    return files, total


def make_snapshot(label: str, files: dict, total: int, dt: datetime.datetime) -> dict:
    return {
        "schema": SCHEMA,
        "label": label,
        "timestamp_utc": utc_iso(dt),
        "file_count": len(files),
        "total_bytes": total,
        "files": files,
    }


def load_snapshot(path: Path) -> dict:
    if not path.is_file():
        raise SystemExit("error: snapshot not found: %s" % path)
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("schema") != SCHEMA:
        raise SystemExit(
            "error: %s is not a %s snapshot (schema=%r)" % (path, SCHEMA, data.get("schema"))
        )
    if "files" not in data or not isinstance(data["files"], dict):
        raise SystemExit("error: snapshot %s has no 'files' map" % path)
    return data


def snapshots_dir(root: Path) -> Path:
    return root / "docs" / "agents" / "snapshots"


def latest_snapshot_path(root: Path) -> Path:
    d = snapshots_dir(root)
    cands = sorted(p for p in d.glob("*.json") if p.is_file()) if d.is_dir() else []
    valid = []
    for p in cands:
        try:
            with open(p, "r", encoding="utf-8") as fh:
                if json.load(fh).get("schema") == SCHEMA:
                    valid.append(p)
        except (OSError, ValueError):
            continue
    if not valid:
        raise SystemExit(
            "error: no %s snapshot found in %s (run 'capture' first)" % (SCHEMA, d)
        )
    # Filenames are UTC-timestamp-prefixed, so lexical sort == chronological.
    return valid[-1]


# --------------------------------------------------------------------------- #
# Ownership parsing + glob matching (AGENT_ROSTER.md)
# --------------------------------------------------------------------------- #

_BACKTICK = re.compile(r"`([^`]+)`")
# A path-like token: contains a slash or a wildcard, no backticks/spaces.
_PATHLIKE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./*?-]*")


def _looks_like_path(tok: str) -> bool:
    tok = tok.strip().rstrip(".,;)")
    return bool(tok) and ("/" in tok or "**" in tok)


def roster_path(root: Path) -> Path:
    return root / "docs" / "agents" / "AGENT_ROSTER.md"


def parse_ownership(root: Path, role: str) -> "list[str]":
    """Parse the exclusive-write globs for `role` from AGENT_ROSTER.md.

    Handles both the active markdown table rows (backtick-quoted globs) and prose
    ownership lines such as 'BOOTSTRAP owns <path> and <path>.'. Raises
    OwnershipParseError (clear, non-silent) if no globs can be found for the role.
    """
    rp = roster_path(root)
    if not rp.is_file():
        raise OwnershipParseError("AGENT_ROSTER.md not found at %s" % rp)
    text = rp.read_text(encoding="utf-8")

    # Only consider the active roster; stop before the superseded 9-role draft.
    cut = text.find("## Superseded")
    active = text if cut < 0 else text[:cut]

    role_u = role.strip().upper()
    globs: "list[str]" = []

    # (a) markdown table rows: | **ROLE** | definition | writes... |
    for line in active.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        first = cells[0].replace("*", "").strip().upper()
        if first != role_u:
            continue
        writes_cell = cells[-1]
        for tok in _BACKTICK.findall(writes_cell):
            tok = tok.strip()
            if _looks_like_path(tok):
                globs.append(tok.rstrip(".,;"))

    # (b) prose ownership lines: '<ROLE> owns <path> and <path>.'
    for line in active.splitlines():
        m = re.match(r"\s*%s\s+owns\b(.*)" % re.escape(role), line, re.IGNORECASE)
        if not m:
            continue
        tail = m.group(1)
        for tok in _PATHLIKE.findall(tail):
            if _looks_like_path(tok):
                globs.append(tok.strip().rstrip(".,;)"))

    # De-duplicate, preserve order.
    seen = set()
    ordered = []
    for g in globs:
        if g not in seen:
            seen.add(g)
            ordered.append(g)

    if not ordered:
        raise OwnershipParseError(
            "no ownership globs found for role %r in %s "
            "(known active roles: TERRA, ENVOY, PILOT, SCRIBE, BOOTSTRAP)" % (role, rp)
        )
    return ordered


def parse_shared_appendonly(root: Path) -> "set[str]":
    """Parse the roster's 'Shared append-only files' list.

    These files may be appended to by any role, so a change to one of them is not an
    ownership violation. Falls back to a small known set if the section is absent.
    """
    rp = roster_path(root)
    shared: "set[str]" = set()
    if rp.is_file():
        text = rp.read_text(encoding="utf-8")
        m = re.search(r"Shared append-only files(.*?)(\n##\s|\Z)", text, re.DOTALL)
        region = m.group(1) if m else ""
        for line in region.splitlines():
            if not line.lstrip().startswith("-"):
                continue
            for tok in _BACKTICK.findall(line):
                tok = tok.strip().rstrip(".,;")
                if _looks_like_path(tok):
                    shared.add(tok)
    if not shared:
        shared = {
            "docs/agents/STATUS_BOARD.md",
            "docs/agents/BLOCKERS.md",
            "docs/agents/CONTRACT_CHANGE_REQUESTS.md",
            "docs/research/004_INDEX_TASK_LOG.md",
            "docs/research/003_LOG_EXPERIMENT.md",
        }
    return shared


def _glob_to_regex(glob: str) -> "re.Pattern":
    """Translate a roster glob to a full-match regex.

    '**' matches across '/'; '*' matches within a path segment; '?' one non-slash
    char. Everything else is literal.
    """
    out = []
    i = 0
    n = len(glob)
    while i < n:
        c = glob[i]
        if c == "*":
            if i + 1 < n and glob[i + 1] == "*":
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(c))
        i += 1
    return re.compile("^" + "".join(out) + "$")


def matches_any(rel_posix: str, globs: "list[str]") -> bool:
    for g in globs:
        if _glob_to_regex(g).match(rel_posix):
            return True
    return False


# --------------------------------------------------------------------------- #
# diff core
# --------------------------------------------------------------------------- #

def compute_diff(before_files: dict, after_files: dict) -> "tuple[list, list, list]":
    before = set(before_files)
    after = set(after_files)
    added = sorted(after - before)
    deleted = sorted(before - after)
    modified = sorted(
        k for k in (before & after)
        if before_files[k].get("sha256") != after_files[k].get("sha256")
    )
    return added, modified, deleted


# --------------------------------------------------------------------------- #
# Command: capture
# --------------------------------------------------------------------------- #

def cmd_capture(args: argparse.Namespace) -> int:
    root = repo_root()
    dt = utc_now()
    files, total = build_manifest(root)
    snap = make_snapshot(args.label, files, total, dt)

    out_dir = snapshots_dir(root)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / ("%s_%s.json" % (utc_stamp(dt), safe_label(args.label)))
    if out_path.exists():
        raise SystemExit("error: refusing to overwrite existing snapshot %s" % out_path)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, indent=2, sort_keys=True)
        fh.write("\n")

    rel_out = out_path.resolve().relative_to(root).as_posix()
    print("CAPTURE ok")
    print("  label       : %s" % args.label)
    print("  timestamp   : %s" % snap["timestamp_utc"])
    print("  file_count  : %d" % snap["file_count"])
    print("  total_bytes : %d (%.2f MB)" % (total, total / 1e6))
    print("  saved       : %s" % rel_out)
    return 0


# --------------------------------------------------------------------------- #
# Command: diff
# --------------------------------------------------------------------------- #

def cmd_diff(args: argparse.Namespace) -> int:
    root = repo_root()

    if args.against_latest:
        if args.before or args.after:
            raise SystemExit("error: --against-latest cannot be combined with --before/--after")
        before_path = latest_snapshot_path(root)
        before_snap = load_snapshot(before_path)
        before_files = before_snap["files"]
        before_label = "%s (%s)" % (before_snap.get("label"), before_path.name)
        after_files, _ = build_manifest(root)
        after_label = "LIVE (working tree)"
    else:
        if not args.before or not args.after:
            raise SystemExit("error: diff requires either --against-latest or both --before and --after")
        before_snap = load_snapshot(Path(args.before))
        after_snap = load_snapshot(Path(args.after))
        before_files = before_snap["files"]
        after_files = after_snap["files"]
        before_label = "%s (%s)" % (before_snap.get("label"), Path(args.before).name)
        after_label = "%s (%s)" % (after_snap.get("label"), Path(args.after).name)

    added, modified, deleted = compute_diff(before_files, after_files)

    print("=== SNAPSHOT DIFF ===")
    print("  before : %s [%d files]" % (before_label, len(before_files)))
    print("  after  : %s [%d files]" % (after_label, len(after_files)))
    print("  summary: +%d added  ~%d modified  -%d deleted"
          % (len(added), len(modified), len(deleted)))
    if not (added or modified or deleted):
        print("  (no changes)")
    if added:
        print("ADDED (%d):" % len(added))
        for f in added:
            print("  + %s" % f)
    if modified:
        print("MODIFIED (%d):" % len(modified))
        for f in modified:
            print("  ~ %s" % f)
    if deleted:
        print("DELETED (%d):" % len(deleted))
        for f in deleted:
            print("  - %s" % f)

    violations: "list[str]" = []
    allowed_shared: "list[str]" = []
    role_globs: "list[str]" = []
    if args.role:
        # parse_ownership raises a clear error (never silent) on failure.
        role_globs = parse_ownership(root, args.role)
        shared = parse_shared_appendonly(root)
        changed = sorted(set(added) | set(modified) | set(deleted))
        for f in changed:
            if matches_any(f, role_globs):
                continue
            if f in shared:
                allowed_shared.append(f)
            else:
                violations.append(f)

        print("--- OWNERSHIP CHECK: role=%s ---" % args.role.upper())
        print("  owned globs      : %d" % len(role_globs))
        print("  changed files    : %d" % len(changed))
        if allowed_shared:
            print("  shared append-only (allowed): %d" % len(allowed_shared))
            for f in allowed_shared:
                print("    = %s" % f)
        if violations:
            print("OWNERSHIP VIOLATION (%d): files changed outside %s ownership"
                  % (len(violations), args.role.upper()))
            for f in violations:
                print("  ! %s" % f)
        else:
            print("  OWNERSHIP OK: no files changed outside ownership")

    if args.json:
        result = {
            "schema": "agent-snapshot-diff-v1",
            "before": {"label": before_snap.get("label"), "file_count": len(before_files)},
            "after": {"label": after_files_label(args), "file_count": len(after_files)},
            "added": added,
            "modified": modified,
            "deleted": deleted,
            "role": args.role.upper() if args.role else None,
            "owned_globs": role_globs,
            "shared_allowed": allowed_shared,
            "violations": violations,
        }
        jp = Path(args.json)
        jp.parent.mkdir(parents=True, exist_ok=True)
        with open(jp, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print("  json written     : %s" % jp)

    if args.role and violations:
        return 2
    return 0


def after_files_label(args: argparse.Namespace) -> str:
    return "LIVE" if args.against_latest else Path(args.after).name


# --------------------------------------------------------------------------- #
# Command: backup
# --------------------------------------------------------------------------- #

def cmd_backup(args: argparse.Namespace) -> int:
    root = repo_root()
    dt = utc_now()

    files, total = build_manifest(root)  # source shas/sizes for verification
    dest = root / "backups" / ("%s_%s" % (utc_stamp(dt), safe_label(args.label)))
    if dest.exists():
        raise SystemExit("error: backup target already exists, refusing to overwrite: %s" % dest)
    dest.mkdir(parents=True, exist_ok=False)  # creates backups/ if needed; never deletes

    copied = 0
    copied_bytes = 0
    mismatches: "list[str]" = []
    for rel, meta in sorted(files.items()):
        src = root / rel
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
        # Verify each copy against the source manifest (size + content hash).
        tsz = target.stat().st_size
        tsha = sha256_of(target)
        if tsz != meta["size"] or tsha != meta["sha256"]:
            mismatches.append(rel)
        copied += 1
        copied_bytes += tsz

    count_ok = (copied == len(files))
    bytes_ok = (copied_bytes == total)
    status = "PASS" if (count_ok and bytes_ok and not mismatches) else "FAIL"

    manifest = make_snapshot(args.label, files, total, dt)
    manifest["backup_dir"] = dest.resolve().relative_to(root).as_posix()
    manifest["backup_verification"] = {
        "status": status,
        "copied_files": copied,
        "copied_bytes": copied_bytes,
        "expected_files": len(files),
        "expected_bytes": total,
        "hash_mismatches": mismatches,
    }
    with open(dest / "MANIFEST.json", "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
        fh.write("\n")

    rel_dest = dest.resolve().relative_to(root).as_posix()
    print("BACKUP %s" % status)
    print("  label        : %s" % args.label)
    print("  dest         : %s" % rel_dest)
    print("  files        : %d / %d expected" % (copied, len(files)))
    print("  bytes        : %d / %d expected (%.2f MB)" % (copied_bytes, total, copied_bytes / 1e6))
    print("  manifest     : %s/MANIFEST.json" % rel_dest)
    if mismatches:
        print("  HASH MISMATCH (%d):" % len(mismatches))
        for f in mismatches:
            print("    ! %s" % f)
    if status != "PASS":
        return 1
    return 0


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agent_snapshot.py",
        description="Workspace snapshot / ownership audit for the git-free "
                    "active_slam_rl_v3 repo (stdlib only, read-only except backup copies).",
    )
    sub = p.add_subparsers(dest="command", required=True)

    pc = sub.add_parser("capture", help="hash the tracked tree into a snapshot JSON")
    pc.add_argument("--label", required=True, help="short name for this snapshot")
    pc.set_defaults(func=cmd_capture)

    pd = sub.add_parser("diff", help="compare two snapshots (or latest-vs-live)")
    pd.add_argument("--before", help="path to the 'before' snapshot JSON")
    pd.add_argument("--after", help="path to the 'after' snapshot JSON")
    pd.add_argument("--against-latest", action="store_true",
                    help="use newest snapshot as before; hash the live tree as after")
    pd.add_argument("--role", help="cross-check changes against this role's ownership (exit 2 on violation)")
    pd.add_argument("--json", help="also write the diff result to this JSON path")
    pd.set_defaults(func=cmd_diff)

    pb = sub.add_parser("backup", help="copy the tracked tree into backups/<UTC>_<label>/")
    pb.add_argument("--label", required=True, help="short name for this backup")
    pb.set_defaults(func=cmd_backup)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except EnvironmentTrackedError as exc:
        print("FATAL: %s" % exc, file=sys.stderr)
        return 3
    except OwnershipParseError as exc:
        print("FATAL: ownership parse failed: %s" % exc, file=sys.stderr)
        return 4


if __name__ == "__main__":
    sys.exit(main())
