"""Contract tests: telemetry writer + schema must satisfy C4.

Modules are loaded by absolute path via ``importlib`` (the repo's standard pattern, mirroring
``test_contracts_synthetic.py``) so the tests do not depend on an editable install or the current
working directory. Only stdlib + torch (transitively, via the lazy contracts import) are touched;
Isaac is never imported.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest


PROJECT = Path(__file__).resolve().parents[2] / "isaac_marl"
REPO = Path(__file__).resolve().parents[3]  # <repo>/isaac_marl/tests/a3d/ -> <repo>
ROOT = "a3d_telemetry_test_pkg"


def _namespace(name: str, path: Path) -> ModuleType:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module
    return module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_namespace(ROOT, PROJECT)
_active3d = _namespace(f"{ROOT}.active3d", PROJECT / "active3d")
_namespace(f"{ROOT}.active3d.telemetry", PROJECT / "active3d" / "telemetry")

# contracts is needed by make_manifest's lazy ``from .. import contracts`` default.
contracts = _load(f"{ROOT}.active3d.contracts", PROJECT / "active3d" / "contracts.py")
setattr(_active3d, "contracts", contracts)
schema = _load(f"{ROOT}.active3d.telemetry.schema", PROJECT / "active3d" / "telemetry" / "schema.py")
writer = _load(f"{ROOT}.active3d.telemetry.writer", PROJECT / "active3d" / "telemetry" / "writer.py")


def _read_jsonl(path: Path) -> list[dict]:
    with open(path, "r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _good_manifest() -> dict:
    return {
        "run_id": "20260721-193237_smoke",
        "experiment_id": "central3d_smoke",
        "role": "SCRIBE",
        "git_sha": None,
        "config_path": "isaac_marl/configs/x.json",
        "config_sha256": "0" * 64,
        "seed_roles": {"env": 2026072010, "policy": 7},
        "device": "cpu",
        "world_sdf_sha256": "a" * 64,
        "split_id": "held_out_16",
        "contract_versions": {"C1": "v1", "C4": "v1"},
    }


def _good_episode() -> dict:
    return {
        "episode": 0,
        "scenario_id": "S00_baseline",
        "decisions": 60,
        "final_coverage": 0.9711,
        "team_return": 1.674,
        "distance": 42.5,
        "collision_events": 0,
        "idle_selections": 3,
        "duplicate_selections": 1,
        "end_reason": "horizon",
    }


# --------------------------------------------------------------------------- #
# Schema validators                                                             #
# --------------------------------------------------------------------------- #
class SchemaTests(unittest.TestCase):
    def test_good_manifest_passes(self):
        schema.validate_manifest(_good_manifest())

    def test_manifest_missing_key_raises(self):
        for key in schema.REQUIRED_MANIFEST_KEYS:
            bad = _good_manifest()
            del bad[key]
            with self.subTest(missing=key):
                with self.assertRaises(schema.TelemetrySchemaError):
                    schema.validate_manifest(bad)

    def test_manifest_git_sha_and_world_hash_may_be_null(self):
        m = _good_manifest()
        m["git_sha"] = None
        m["world_sdf_sha256"] = None
        schema.validate_manifest(m)  # must not raise

    def test_manifest_bool_seed_rejected(self):
        m = _good_manifest()
        m["seed_roles"] = {"env": True}  # bool is not a valid int seed
        with self.assertRaises(schema.TelemetrySchemaError):
            schema.validate_manifest(m)

    def test_good_metric_records_pass(self):
        schema.validate_metric_record({"t": 0, "kind": "decision", "coverage": 0.5})
        schema.validate_metric_record({"t": 12, "kind": "update", "loss": 1.0})

    def test_metric_bad_kind_raises(self):
        with self.assertRaises(schema.TelemetrySchemaError):
            schema.validate_metric_record({"t": 0, "kind": "frame"})

    def test_metric_negative_t_allowed(self):
        # C4 only types 't' as an int monotonic counter; sign is not bounded (see review finding).
        schema.validate_metric_record({"t": -1, "kind": "decision"})

    def test_manifest_types_only_no_nonempty_constraint(self):
        # C4 constrains these keys' types, not their emptiness (see review finding).
        m = _good_manifest()
        m["run_id"] = ""
        m["experiment_id"] = ""
        m["role"] = ""
        schema.validate_manifest(m)  # must not raise

    def test_metric_bool_t_rejected(self):
        with self.assertRaises(schema.TelemetrySchemaError):
            schema.validate_metric_record({"t": True, "kind": "decision"})

    def test_metric_missing_t_raises(self):
        with self.assertRaises(schema.TelemetrySchemaError):
            schema.validate_metric_record({"kind": "decision"})

    def test_good_episode_passes(self):
        schema.validate_episode_record(_good_episode())

    def test_episode_missing_key_raises(self):
        for key in schema.REQUIRED_EPISODE_KEYS:
            bad = _good_episode()
            del bad[key]
            with self.subTest(missing=key):
                with self.assertRaises(schema.TelemetrySchemaError):
                    schema.validate_episode_record(bad)

    def test_episode_wrong_type_raises(self):
        bad = _good_episode()
        bad["final_coverage"] = "0.97"  # str, not number
        with self.assertRaises(schema.TelemetrySchemaError):
            schema.validate_episode_record(bad)


# --------------------------------------------------------------------------- #
# Path guard (the C4 hard rule)                                                 #
# --------------------------------------------------------------------------- #
class PathGuardTests(unittest.TestCase):
    def test_real_vendor_tree_blocks_before_creating_anything(self):
        # base_dir pointing INTO the repo's real environment/ vendor tree must raise, and the
        # guard fires before any mkdir so nothing is created under the read-only tree.
        vendor = REPO / "environment"
        self.assertTrue(vendor.is_dir(), "expected the repo vendor tree at <repo>/environment")
        for base in (vendor, vendor / "sub" / "dir"):
            with self.subTest(base=base):
                with self.assertRaises(writer.TelemetryPathError):
                    writer.RunWriter("exp", "run", base_dir=base)
        self.assertFalse((vendor / "runs").exists())

    def test_vendor_guard_function_normalizes_trailing_dot(self):
        # The guard must see through Windows trailing-dot/space aliasing of the vendor component.
        vendor = REPO / "environment"
        for alias in ("environment", "environment.", "ENVIRONMENT ", "Environment."):
            with self.subTest(alias=alias):
                target = vendor.parent / alias / "runs" / "active_exploration_3d" / "e" / "r"
                with self.assertRaises(writer.TelemetryPathError):
                    writer._assert_not_under_vendor(target)

    def test_unrelated_environment_ancestor_is_allowed(self):
        # A directory merely NAMED 'environment' that is not the repo vendor tree is permitted
        # (C4 forbids only the real vendor tree). The guard must not false-positive on it.
        with tempfile.TemporaryDirectory() as tmp:
            resolved = writer._assert_not_under_vendor(
                Path(tmp) / "Environment" / "runs" / "active_exploration_3d" / "e" / "r"
            )
            self.assertTrue(str(resolved))  # returned, did not raise

    def test_normal_base_dir_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with writer.RunWriter("exp", "run", base_dir=tmp) as w:
                self.assertTrue(w.run_dir.exists())

    def test_separator_and_dotdot_segments_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for exp, run_id in (("../escape", "run"), ("exp", "a/b"), ("a\\b", "run")):
                with self.subTest(exp=exp, run_id=run_id):
                    with self.assertRaises(ValueError):
                        writer.RunWriter(exp, run_id, base_dir=tmp)

    def test_drive_colon_segment_rejected(self):
        # A drive/colon segment would resolve OUT of base_dir (drive-relative) — must be rejected.
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                writer.RunWriter("D:evil", "run", base_dir=tmp)
            with self.assertRaises(ValueError):
                writer.RunWriter("exp", "C:evil", base_dir=tmp)

    def test_trailing_dot_or_space_segment_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            for exp in ("environment.", "run ", "trail."):
                with self.subTest(exp=exp):
                    with self.assertRaises(ValueError):
                        writer.RunWriter(exp, "run", base_dir=tmp)

    def test_vendor_name_segment_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                writer.RunWriter("environment", "run", base_dir=tmp)
            with self.assertRaises(ValueError):
                writer.RunWriter("exp", "ENVIRONMENT", base_dir=tmp)


# --------------------------------------------------------------------------- #
# RunWriter directory layout + manifest                                         #
# --------------------------------------------------------------------------- #
class RunWriterLayoutTests(unittest.TestCase):
    def test_run_dir_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            with writer.RunWriter("central3d_smoke", "RID", base_dir=tmp) as w:
                self.assertEqual(
                    w.run_dir.parts[-4:],
                    ("runs", "active_exploration_3d", "central3d_smoke", "RID"),
                )

    def test_manifest_write_and_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            with writer.RunWriter("exp", "RID", base_dir=tmp) as w:
                path = w.write_manifest(_good_manifest())
                self.assertTrue(path.exists())
                loaded = json.loads(path.read_text(encoding="utf-8"))
                schema.validate_manifest(loaded)
                self.assertEqual(loaded["experiment_id"], "central3d_smoke")

    def test_manifest_write_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            with writer.RunWriter("exp", "RID", base_dir=tmp) as w:
                w.write_manifest(_good_manifest())
                with self.assertRaises(FileExistsError):
                    w.write_manifest(_good_manifest())

    def test_make_manifest_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "cfg.json"
            cfg.write_text('{"a": 1}', encoding="utf-8")
            manifest = writer.make_manifest(
                run_id="RID",
                experiment_id="exp",
                role="SCRIBE",
                config_path=str(cfg),
                seed_roles={"env": 2026072010},
                device="cpu",
                split_id="held_out_16",
                cwd=tmp,
            )
            schema.validate_manifest(manifest)
            self.assertIsNone(manifest["git_sha"])  # tmp is not a git repo
            self.assertEqual(manifest["config_sha256"], hashlib.sha256(b'{"a": 1}').hexdigest())
            self.assertEqual(manifest["contract_versions"], dict(contracts.CONTRACT_VERSIONS))


# --------------------------------------------------------------------------- #
# JSONL append-only + ASCII                                                     #
# --------------------------------------------------------------------------- #
class JsonlAppendTests(unittest.TestCase):
    def test_metric_append_and_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            with writer.RunWriter("exp", "RID", base_dir=tmp) as w:
                w.append_metric({"t": 0, "kind": "decision", "coverage": 0.1})
                w.log_decision(1, coverage=0.2)
                w.log_update(2, loss=3.0)
            rows = _read_jsonl(Path(tmp) / "runs" / "active_exploration_3d" / "exp" / "RID" / "metrics.jsonl")
            self.assertEqual([r["t"] for r in rows], [0, 1, 2])
            self.assertEqual([r["kind"] for r in rows], ["decision", "decision", "update"])
            for r in rows:
                schema.validate_metric_record(r)

    def test_metric_append_is_append_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runs" / "active_exploration_3d" / "exp" / "RID" / "metrics.jsonl"
            with writer.RunWriter("exp", "RID", base_dir=tmp) as w:
                w.append_metric({"t": 0, "kind": "decision"})
            first = path.read_text(encoding="utf-8")
            # A second writer on the same run must append, never truncate the first line.
            with writer.RunWriter("exp", "RID", base_dir=tmp) as w:
                w.append_metric({"t": 1, "kind": "update"})
            second = path.read_text(encoding="utf-8")
            self.assertTrue(second.startswith(first))
            self.assertEqual(len(second.splitlines()), 2)

    def test_bad_metric_not_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            with writer.RunWriter("exp", "RID", base_dir=tmp) as w:
                with self.assertRaises(schema.TelemetrySchemaError):
                    w.append_metric({"t": 0, "kind": "nope"})
            # The invalid record must not have created / written the file.
            self.assertFalse((Path(tmp) / "runs" / "active_exploration_3d" / "exp" / "RID" / "metrics.jsonl").exists())

    def test_episode_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            with writer.RunWriter("exp", "RID", base_dir=tmp) as w:
                w.append_episode(_good_episode())
            rows = _read_jsonl(Path(tmp) / "runs" / "active_exploration_3d" / "exp" / "RID" / "episodes.jsonl")
            self.assertEqual(len(rows), 1)
            schema.validate_episode_record(rows[0])

    def test_output_is_ascii(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "runs" / "active_exploration_3d" / "exp" / "RID" / "metrics.jsonl"
            with writer.RunWriter("exp", "RID", base_dir=tmp) as w:
                w.append_metric({"t": 0, "kind": "decision", "note": "안녕"})  # non-ASCII value
            raw = path.read_bytes()
            raw.decode("ascii")  # must not raise: ensure_ascii escapes non-ASCII


# --------------------------------------------------------------------------- #
# Helpers                                                                        #
# --------------------------------------------------------------------------- #
class HelperTests(unittest.TestCase):
    def test_sha256_helpers(self):
        self.assertEqual(writer.sha256_of_bytes(b"abc"), hashlib.sha256(b"abc").hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "f.bin"
            f.write_bytes(b"hello world")
            self.assertEqual(writer.sha256_of_file(f), hashlib.sha256(b"hello world").hexdigest())

    def test_make_run_id_sanitizes(self):
        rid = writer.make_run_id("smoke/v1", "2026-07-21T19:32:37+09:00")
        self.assertNotIn("/", rid)
        self.assertNotIn(":", rid)
        self.assertTrue(rid.endswith("smoke-v1"))

    def test_current_git_sha_non_repo_is_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(writer.current_git_sha(tmp))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
