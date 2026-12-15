# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from modes import clicky
from openjarvis.jarvis_routing.personal import guidance, handle


class PersonalTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"JARVIS_PERSONAL_DB": str(Path(tmp) / "test.db")}))

    def test_recall_across_processes(self):
        handle("Remember that the garden uses raised beds")
        reply = subprocess.check_output([sys.executable, "-c",
            "from openjarvis.jarvis_routing.personal import handle; print(handle('What do you remember about beds?'))"],
            text=True)
        self.assertIn("garden uses raised beds", reply)
        self.assertIn("already exists", handle("/remember the garden uses raised beds"))
        self.assertIn("Updated", handle("/correct 1 The garden uses pots"))
        self.assertNotIn("raised beds", handle("/memories"))
        self.assertIn("garden uses pots", handle("montre mes souvenirs"))
        handle("/forget 1")
        self.assertIn("No matching", handle("/memories"))

    def test_task_isolation(self):
        handle("/project Garden")
        handle("add a task to label pots")
        self.assertIn("label pots", handle("/tasks"))
        handle("/project School")
        self.assertIn("No matching", handle("/done 1"))
        handle("/project Garden")
        handle("/done 1")
        self.assertIn("[done]", handle("/tasks"))
        handle("/reopen 1")
        self.assertNotIn("[done]", handle("/tasks"))

    def test_preferences_and_local_clicky(self):
        handle("/style brief")
        handle("/language french")
        self.assertIn("brief", guidance())
        self.assertIn("French", guidance())
        with patch.object(sys, "argv", ["clicky", "retiens que les pots sont verts"]), patch("builtins.input",
                side_effect=AssertionError("unexpected capture prompt")), patch("builtins.print"):
            self.assertEqual(clicky.main(), 0)
        self.assertIn("verts", handle("/memories"))
        self.assertNotIn("verts", guidance())

    def test_clicky_session_controls(self):
        with patch.object(sys, "argv", ["clicky", "--follow-up", "first"]), patch("builtins.input",
                side_effect=["y", "/reset", "/unmute", "second", "/mute", "third", "/quit"]), patch(
                "builtins.print"), patch.object(clicky, "capture_display", return_value="image") as capture, patch.object(
                clicky, "ask_about_screen", return_value="answer") as ask, patch.object(
                clicky.subprocess, "run", side_effect=OSError("voice unavailable")) as speech:
            self.assertEqual(clicky.main(), 0)
        capture.assert_called_once()
        self.assertEqual(speech.call_count, 2)
        self.assertEqual(ask.call_count, 3)
        self.assertEqual(ask.call_args_list[1].kwargs["history"], ())

    def test_next_and_shared_slack_feedback(self):
        from phone.slack import owner_reply
        from unittest.mock import Mock
        junk = Mock()
        self.assertIn("Improvement note", owner_reply("Your answers are too long.", junk))
        self.assertIn("brief", guidance())
        self.assertIn("brief", handle("/lessons"))
        handle("/task buy soil")
        handle("/task plant mint")
        self.assertIn("buy soil", owner_reply("What's next?", junk))
        handle("/done 1")
        self.assertIn("plant mint", owner_reply("What's next?", junk))
        junk.handle.assert_not_called()
        handle("/project school")
        self.assertIn("No open tasks", handle("/next"))
        handle("/style auto")
        self.assertNotIn("brief", handle("/lessons"))

    def test_local_followup_and_refresh_after_desktop_action(self):
        answers = ["/task water mint", "What's next?", "screen question", "y", "Open Calculator",
                   "second screen question", "y", "/quit"]
        def desktop(text):
            return "Opened Calculator." if text == "Open Calculator" else None
        with patch.object(sys, "argv", ["lumadeck", "--follow-up", "--quiet", "/project garden"]), patch(
                "builtins.input", side_effect=answers), patch("builtins.print") as output, patch.object(
                clicky, "desktop_command", side_effect=desktop), patch.object(
                clicky, "capture_display", side_effect=["first image", "fresh image"]), patch.object(
                clicky, "ask_about_screen", return_value="answer") as ask:
            self.assertEqual(clicky.main(), 0)
        self.assertIn("Next in garden: water mint", str(output.call_args_list))
        self.assertEqual([call.kwargs["image"] for call in ask.call_args_list], ["first image", "fresh image"])
        self.assertEqual(ask.call_args.kwargs["history"], ())
