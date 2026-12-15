# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
import base64
from datetime import date
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from openjarvis.jarvis_routing import advanced, personal
from openjarvis.cli._voice_chat import record_voice
from modes import visual_input


class AdvancedTests(unittest.TestCase):
    def test_mic_failure_keeps_chat_open(self):
        with patch("openjarvis.speech.voice_io.record_until_silence",side_effect=OSError("permission denied")):
            self.assertIsNone(record_voice(Mock(),Mock()))

    def test_briefing_respects_project_and_permissions(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{"JARVIS_PERSONAL_DB":d+"/memory.db"}):
            personal.handle("/task water mint")
            personal.handle("/event "+date.today().isoformat()+" presentation")
            body=personal.handle("daily briefing")
            self.assertIn("water mint",body)
            self.assertIn("presentation",body)
            personal.handle("/memory task off")
            self.assertNotIn("water mint",personal.handle("/briefing"))
            personal.handle("/project other")
            self.assertNotIn("presentation",personal.handle("/briefing"))

    def test_allowlisted_device_state_and_restore(self):
        env={"JARVIS_HA_URL":"https://home.invalid","JARVIS_HA_TOKEN":"fixture",
             "JARVIS_HA_ENTITIES":"light.desk sensor.garden"}
        with patch.dict(os.environ,env),patch.object(advanced.httpx,"Client") as factory:
            client=factory.return_value.__enter__.return_value
            self.assertIn("outside",advanced.device("on light.unknown"))
            self.assertIn("read-only",advanced.device("on sensor.garden"))
            factory.assert_not_called()
            client.get.return_value.json.side_effect=[{"state":"off"},{"state":"on"}]
            self.assertIn("Restore previous",advanced.device("on light.desk"))
            client.post.assert_called_once_with("/api/services/light/turn_on",json={"entity_id":"light.desk"})

    def test_png_input(self):
        with tempfile.TemporaryDirectory() as d:
            pic=Path(d)/"tiny.png"
            pic.write_bytes(base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jNioAAAAASUVORK5CYII="))
            self.assertTrue(base64.b64decode(visual_input.file_image(pic)).startswith(b"\x89PNG"))
