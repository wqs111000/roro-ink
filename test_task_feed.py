from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import task_feed


class TaskFeedTest(unittest.TestCase):
    def setUp(self):
        fixture = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(fixture.cleanup)
        self.path = Path(fixture.name) / "private" / "task.json"
        task_path = patch.object(task_feed, "TASK_FILE", self.path)
        task_path.start()
        self.addCleanup(task_path.stop)

    def test_cli_records_real_success_and_failure_without_persisting_arguments(self):
        task_ids = set()
        for exit_code, expected in ((0, "success"), (7, "failed")):
            with self.subTest(exit_code=exit_code):
                command = [sys.executable, "-B", "-c", f"raise SystemExit({exit_code})", "private-argument"]
                with patch.object(sys, "argv", ["task_feed.py", "--", *command]):
                    self.assertEqual(task_feed.main(), exit_code)

                raw_snapshot = self.path.read_text(encoding="utf-8")
                self.assertNotIn("private-argument", raw_snapshot)
                self.assertNotIn("SystemExit", raw_snapshot)
                self.assertEqual(json.loads(raw_snapshot)["exit_code"], exit_code)
                view = task_feed.read_task()
                self.assertEqual(set(view), {"status", "updated", "summary", "id"})
                self.assertEqual(view["status"], expected)
                self.assertIn(f"退出码 {exit_code}", view["summary"])
                self.assertRegex(view["id"], r"^[0-9a-f]{8}$")
                self.assertRegex(view["updated"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} [-+]\d{4}$")
                self.assertNotIn(view["id"], task_ids)
                task_ids.add(view["id"])
                self.assertEqual(list(self.path.parent.glob("*.tmp")), [])

    def test_waiting_writes_a_heartbeat_and_keeps_the_task_id(self):
        command = ["test-command"]
        ids = []

        def wait(timeout):
            self.assertEqual(timeout, task_feed.HEARTBEAT_SECONDS)
            current = task_feed.read_task()
            self.assertEqual(current["status"], "running")
            ids.append(current["id"])
            if len(ids) == 1:
                raise subprocess.TimeoutExpired(command, timeout)
            return 0

        process = Mock()
        process.wait.side_effect = wait
        with (
            patch.object(task_feed.subprocess, "Popen", return_value=process) as popen,
            patch.object(task_feed, "_write_snapshot", wraps=task_feed._write_snapshot) as write_snapshot,
        ):
            self.assertEqual(task_feed._run_task(command, self.path), 0)
        popen.assert_called_once_with(command, shell=False)
        self.assertEqual([call.args[2] for call in write_snapshot.call_args_list], ["running", "running", "success"])
        self.assertEqual(ids, [task_feed.read_task()["id"]] * 2)

    def test_stale_running_task_preserves_its_last_update(self):
        self.path.parent.mkdir()
        started_at = 1797043200
        with patch.object(task_feed.time, "time", return_value=started_at):
            task_feed._write_snapshot(self.path, "abc123de", "running")
            current = task_feed.read_task()
            self.assertEqual(current["status"], "running")
        with patch.object(task_feed.time, "time", return_value=started_at + task_feed.STALE_SECONDS + 1):
            stale = task_feed.read_task()
        self.assertEqual(stale["status"], "stale")
        self.assertEqual(stale["id"], current["id"])
        self.assertEqual(stale["updated"], current["updated"])

    def test_missing_or_corrupt_state_returns_unknown(self):
        self.assertEqual(task_feed.read_task()["status"], "unknown")
        self.path.parent.mkdir()
        for corrupted in ("invalid JSON", "null", '{"status":"running","id":"private-path","updated_at":1}'):
            with self.subTest(corrupted=corrupted):
                self.path.write_text(corrupted, encoding="utf-8")
                view = task_feed.read_task()
                self.assertEqual(view["status"], "unknown")
                self.assertEqual(view["id"], "")
                self.assertEqual(view["updated"], "")

    def test_launch_failure_uses_a_fixed_summary(self):
        command = ["private-missing-command"]
        with patch.object(task_feed.subprocess, "Popen", side_effect=OSError("private-path")):
            with redirect_stderr(StringIO()) as error:
                self.assertEqual(task_feed._run_task(command, self.path), 127)
        view = task_feed.read_task()
        self.assertEqual(view["status"], "failed")
        self.assertIn("无法启动本地测试", view["summary"])
        for private_value in (*command, "private-path"):
            self.assertNotIn(private_value, self.path.read_text(encoding="utf-8"))
            self.assertNotIn(private_value, error.getvalue())

    def test_interrupt_stops_the_process_and_records_failure(self):
        process = Mock()
        process.wait.side_effect = (KeyboardInterrupt, 0)
        process.poll.return_value = None
        with patch.object(task_feed.subprocess, "Popen", return_value=process):
            self.assertEqual(task_feed._run_task(["test-command"], self.path), 130)
        process.terminate.assert_called_once_with()
        view = task_feed.read_task()
        self.assertEqual(view["status"], "failed")
        self.assertIn("已中断", view["summary"])

    def test_concurrent_task_cannot_replace_active_task_state(self):
        self.path.parent.mkdir()
        with self.path.with_name("task.lock").open("a+b") as lock:
            task_feed._claim_writer(lock)
            task_feed._write_snapshot(self.path, "abcd1234", "running")
            with patch.object(task_feed.subprocess, "Popen") as popen, redirect_stderr(StringIO()):
                self.assertEqual(task_feed._run_task(["other-command"], self.path), 2)
                popen.assert_not_called()
            self.assertEqual(task_feed.read_task()["id"], "abcd1234")


if __name__ == "__main__":
    unittest.main()
