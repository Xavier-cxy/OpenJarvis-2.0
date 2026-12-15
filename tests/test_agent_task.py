# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Tests for the supervised agent task runner."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import agent_task
from agent_task import Activity, Task, Step, run_task, approve, request_stop, clear_stop


class AgentTaskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.journal = Activity(self.root / "activity.log")
        self.stop = self.root / "stop"

    def events(self):
        return [json.loads(line)["event"] for line in self.journal.recent(100)]

    def task(self):
        ran = []
        steps = [
            Step("prepare", lambda: ran.append("prepare") or "ok"),
            Step("change", lambda: ran.append("change") or "ok", consequential=True),
            Step("verify", lambda: ran.append("verify") or "ok"),
        ]
        return Task("t", "title", steps), ran

    def test_denied_approval_stops_before_consequential_step(self):
        task, ran = self.task()
        result = run_task(task, approver=lambda _: False, activity=self.journal, stop_path=self.stop)
        self.assertEqual(result["status"], "denied")
        self.assertEqual(ran, ["prepare"])
        self.assertEqual(self.events().count("step_ok"), 1)
        for event in ("approval_requested", "denied", "aborted"):
            self.assertIn(event, self.events())

    def test_approved_runs_all_steps_and_logs(self):
        task, ran = self.task()
        prompts = []

        def approver(prompt):
            prompts.append(prompt)
            return True

        result = run_task(task, approver=approver, activity=self.journal, stop_path=self.stop)
        self.assertEqual(result["status"], "done")
        self.assertEqual(ran, ["prepare", "change", "verify"])
        self.assertEqual(self.events().count("step_ok"), 3)
        self.assertIn("approved", self.events())
        self.assertIn("done", self.events())
        self.assertIn("change", prompts[0])

    def test_emergency_stop_prevents_all_steps(self):
        self.stop.write_text("stop\n", encoding="utf-8")
        task, ran = self.task()
        result = run_task(task, approver=lambda _: True, activity=self.journal, stop_path=self.stop)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(ran, [])
        self.assertIn("stopped", self.events())
        self.assertIn("aborted", self.events())

    def test_stop_request_and_clear(self):
        request_stop(self.stop, self.journal, "t")
        self.assertTrue(self.stop.exists())
        self.assertIn("stop_requested", self.events())
        clear_stop(self.stop)
        self.assertFalse(self.stop.exists())

    def test_approve_tokens(self):
        for token in ("y", "Y", "yes", "OUI", "o"):
            self.assertTrue(approve("?", [token]))
        for token in ("n", "no", "", "maybe"):
            self.assertFalse(approve("?", [token]))

    def test_step_failure_is_logged_and_stops(self):
        def boom():
            raise ValueError("panne")

        task = Task("t", "title", [Step("bad", boom), Step("never", lambda: "ok")])
        result = run_task(task, activity=self.journal, stop_path=self.stop)
        self.assertEqual(result["status"], "failed")
        self.assertIn("step_failed", self.events())
        self.assertEqual(self.events().count("step_ok"), 0)

    def test_demo_task_shape(self):
        task = agent_task.demo_task()
        self.assertEqual(task.id, "demo_hologram")
        self.assertEqual(len(task.steps), 3)
        self.assertEqual([step.consequential for step in task.steps], [False, True, False])

    def test_demo_task_build_step_uses_tool(self):
        outcome = SimpleNamespace(success=True, content="modèle envoyé")
        calls = []

        def execute(**kwargs):
            calls.append(kwargs)
            return outcome

        with patch.object(agent_task, "_make3d_tool",
                          return_value=SimpleNamespace(execute=execute)):
            detail = agent_task.demo_task().steps[1].run()
        self.assertEqual(detail, "modèle envoyé")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["name"], "agent-demo")
        self.assertEqual(calls[0]["style"], "holo")
        self.assertEqual(calls[0]["parts"], agent_task.PARTS)

    def test_demo_task_verify_step_checks_glb(self):
        verify = agent_task.demo_task().steps[2].run
        with patch.object(agent_task, "_model_path",
                          return_value=self.root / "valid.glb"):
            (self.root / "valid.glb").write_bytes(b"glTF" + b"rest")
            self.assertIn("GLB vérifié", verify())
            (self.root / "valid.glb").write_bytes(b"nope")
            with self.assertRaises(ValueError):
                verify()

    def test_approval_polls_stop_flag(self):
        self.stop.write_text("stop\n", encoding="utf-8")
        with self.assertRaises(agent_task.EmergencyStop):
            agent_task.approve("Continuer ?", stop_path=self.stop)


if __name__ == "__main__":
    unittest.main()
