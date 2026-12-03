#!/usr/bin/env python3
"""Focused standard-library tests for the persistent queue lifecycle and corruption guards."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
import unittest

import queue_cli as q


class QueueLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "docs" / "research" / "logs").mkdir(parents=True)
        self.log = self.root / "docs" / "research" / "logs" / "auto.md"
        self.log.write_text("# immutable test log\n", encoding="utf-8")
        self.paths = q.paths_for(self.root)
        args = argparse.Namespace(queue_id="test-queue", primary_log=self.log.relative_to(self.root).as_posix())
        q.command_init(self.paths, args)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_init_claim_complete_readies_dependency_and_replays(self) -> None:
        self.assertEqual(q.command_next(self.paths)["next"], "AUTO-000")
        q.command_claim(self.paths, "AUTO-000")
        complete = argparse.Namespace(item="AUTO-000", status="PASS", log=str(self.log), summary='{"ok":true}')
        result = q.command_complete(self.paths, complete)
        self.assertEqual(result["ready_item_ids"], ["TERRA-019A2"])
        self.assertEqual(q.command_next(self.paths)["next"], "TERRA-019A2")
        self.assertEqual(q.verify_disk(self.paths)["events"], 3)

    def test_second_init_is_refused(self) -> None:
        args = argparse.Namespace(queue_id="other", primary_log=str(self.log))
        with self.assertRaises(q.QueueError):
            q.command_init(self.paths, args)

    def test_concurrent_live_lock_is_refused(self) -> None:
        self.paths["locks"].mkdir(parents=True, exist_ok=True)
        q.atomic_json_write(self.paths["lock"], {"pid": __import__("os").getpid(), "host": __import__("socket").gethostname(), "created_utc": q.utc_now(), "command": "other"})
        with self.assertRaises(q.QueueError):
            q.command_claim(self.paths, "AUTO-000")

    def test_consistent_stale_local_lock_is_recovered_and_recorded(self) -> None:
        self.paths["locks"].mkdir(parents=True, exist_ok=True)
        stale = {"pid": 2147483647, "host": __import__("socket").gethostname(), "created_utc": q.utc_now(), "command": "crashed"}
        q.atomic_json_write(self.paths["lock"], stale)
        result = q.command_claim(self.paths, "AUTO-000")
        self.assertEqual(result["claimed"], "AUTO-000")
        events = q.read_events(self.paths["events"])
        self.assertEqual([event["event"] for event in events[-2:]], ["LOCK_RECOVERED", "ITEM_CLAIMED"])
        q.verify_disk(self.paths)

    def test_event_tamper_is_detected(self) -> None:
        data = self.paths["events"].read_bytes()
        self.paths["events"].write_bytes(data.replace(b"QUEUE_INITIALIZED", b"QUEUE_CORRUPTED", 1))
        with self.assertRaises(q.QueueError):
            q.verify_disk(self.paths)

    def test_queue_tamper_is_detected(self) -> None:
        queue = json.loads(self.paths["queue"].read_text(encoding="utf-8"))
        queue["items"][0]["title"] = "tampered"
        q.atomic_json_write(self.paths["queue"], queue)
        with self.assertRaises(q.QueueError):
            q.verify_disk(self.paths)

    def test_vendor_authorization_is_rejected(self) -> None:
        queue = json.loads(self.paths["queue"].read_text(encoding="utf-8"))
        item = queue["items"][0]
        item["authorized_paths"] = ["environment/**"]
        with self.assertRaises(q.QueueError):
            q.validate_item(item)

    def test_nonfinite_json_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            q.pretty_bytes({"bad": float("nan")})

    def _block_queue(self) -> bytes:
        q.command_claim(self.paths, "AUTO-000")
        complete = argparse.Namespace(
            item="AUTO-000",
            status="PASS",
            log=str(self.log),
            summary='{"hard_blocker":"test blocker"}',
        )
        q.command_complete(self.paths, complete)
        self.assertEqual(q.command_next(self.paths)["terminal_status"], "BLOCKED")
        return self.paths["events"].read_bytes()

    def test_authorized_resume_appends_replayable_event_and_preserves_prefix(self) -> None:
        prefix = self._block_queue()
        args = argparse.Namespace(authority="direct user message", reason="new evidence cycle")
        result = q.command_authorize_resume(self.paths, args)
        self.assertTrue(result["authorized_resume"])
        self.assertEqual(result["terminal_status"], "ACTIVE")
        self.assertEqual(result["next"], "TERRA-019A2")
        self.assertTrue(self.paths["events"].read_bytes().startswith(prefix))
        events = q.read_events(self.paths["events"])
        self.assertEqual(events[-1]["event"], "QUEUE_RESUMED")
        self.assertEqual(events[-1]["payload"]["previous_hard_blocker"], "test blocker")
        q.verify_disk(self.paths)

    def test_authorized_resume_rejects_active_and_empty_authority(self) -> None:
        args = argparse.Namespace(authority="direct user message", reason="new evidence cycle")
        with self.assertRaises(q.QueueError):
            q.command_authorize_resume(self.paths, args)
        self._block_queue()
        with self.assertRaises(q.QueueError):
            q.command_authorize_resume(
                self.paths,
                argparse.Namespace(authority=" ", reason="new evidence cycle"),
            )

    def test_authorized_resume_rejects_complete_queue(self) -> None:
        q.command_claim(self.paths, "AUTO-000")
        q.command_complete(
            self.paths,
            argparse.Namespace(
                item="AUTO-000", status="PASS", log=str(self.log), summary='{"ok":true}'
            ),
        )
        item = json.loads(json.dumps(q.read_json(self.paths["queue"])["items"][1]))
        item.update(
            {
                "id": "AUTO-999",
                "task_id": "AUTO-999",
                "title": "Test terminal completion",
                "priority": 999,
                "status": "READY",
                "depends_on": ["AUTO-000"],
                "attempt": 0,
                "max_attempts": 1,
                "single_change": "Exercise terminal completion in an isolated test queue.",
                "result_log": None,
                "result_summary": None,
            }
        )
        q.command_enqueue(self.paths, json.dumps(item))
        q.command_claim(self.paths, "AUTO-999")
        q.command_complete(
            self.paths,
            argparse.Namespace(
                item="AUTO-999", status="PASS", log=str(self.log), summary='{"ok":true}'
            ),
        )
        self.assertEqual(q.command_next(self.paths)["terminal_status"], "COMPLETE")
        with self.assertRaises(q.QueueError):
            q.command_authorize_resume(
                self.paths,
                argparse.Namespace(authority="direct user message", reason="must be refused"),
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
