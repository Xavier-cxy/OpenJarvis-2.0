# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
import subprocess
import unittest
from unittest.mock import patch

from openjarvis.jarvis_routing import lumadeck


class DesktopControls(unittest.TestCase):
    def test_structured_controls(self):
        for text, expected in [
            ("Open Calculator", ("open", "calculator", "")),
            ("Scroll UP in Safari", ("page", "safari", "up")),
            ("Click the All Clear button in Calculator", ("click", "calculator", "All Clear")),
            ("Select all in TextEdit", ("key", "textedit", "a")),
        ]:
            self.assertEqual(lumadeck.parse(text), expected)
        with patch.object(subprocess, "run") as run:
            self.assertIsNone(lumadeck.handle("What does Open Calculator mean?"))
            self.assertIn("Mac controls", lumadeck.handle("/mac do something unknown"))
            run.assert_not_called()

    def test_literal_draft(self):
        value = 'Mint 🌱; "keep quotes"\nLine 2'
        with patch.object(subprocess, "run") as run:
            lumadeck.handle("Open TextEdit and type " + value)
            self.assertEqual(run.call_args.args[0], ["/usr/bin/open", "-f"])
            self.assertEqual(run.call_args.kwargs["input"], value)

    def test_control_failure(self):
        with patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(
                1, "osascript", stderr="Accessibility denied")) as run:
            self.assertIn("Accessibility denied", lumadeck.handle("scroll down in Safari"))
            self.assertEqual(run.call_count, 1)
