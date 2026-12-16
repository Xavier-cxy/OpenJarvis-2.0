"""Tests for the ui-v2 shell server and its real local controls."""
import json
import os
import re
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ui_v2 import server


class ShellTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TemporaryDirectory())
        root = Path(self.tmp)
        self.state = root / "state.json"
        self.stop = root / "stop"
        self.activity = root / "activity.log"
        env_file = root / ".env"
        config = root / "config.toml"
        config.write_text('[intelligence]\ndefault_model = "qwen3.5:4b"\n', encoding="utf-8")
        env_file.write_text("GEMINI_API_KEY=\nNVIDIA_API_KEY=\n", encoding="utf-8")
        values = {
            "JARVIS_UI_V2_STATE": str(self.state),
            "JARVIS_AGENT_STOP": str(self.stop),
            "JARVIS_UI_V2_ACTIVITY": str(self.activity),
            "JARVIS_UI_V2_ENV": str(env_file),
            "JARVIS_UI_V2_CONFIG": str(config),
            "JARVIS_UI_V2_DATA": str(Path(self.tmp) / "data"),
        }
        self.enterContext(patch.dict(os.environ, values))
        self.httpd = server.create_server(port=0)
        self.port = self.httpd.server_address[1]
        thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(self.httpd.server_close)

    def get(self, route):
        with urlopen(f"http://127.0.0.1:{self.port}{route}", timeout=5) as response:
            status = response.status
            body = response.read().decode("utf-8")
        if route.startswith("/api/"):
            return status, json.loads(body)
        return status, body

    def post(self, route, payload):
        request = Request(
            f"http://127.0.0.1:{self.port}{route}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            return error.code, error.read().decode("utf-8")

    def test_shell_structure(self):
        _, html = self.get("/")
        for label in ("Chat", "Tasks", "Projects", "Search", "Explore", "Artifacts",
                      "Plugins", "Models", "Settings"):
            self.assertIn(label, html)
        for control in ("model-picker", "effort", "work-mode", "mic-status",
                        "model-status", "stop", "details", "theme"):
            self.assertIn('id="' + control + '"', html)
        for name in ("chat", "tasks", "projects", "search", "explore", "artifacts",
                     "plugins", "models", "settings"):
            self.assertIn('id="screen-' + name + '"', html)
        self.assertIn('data-theme="dark"', html)

    def test_assets(self):
        _, css = self.get("/styles.css")
        self.assertIn("--accent", css)
        self.assertIn('data-theme="light"', css)
        self.assertIn("prefers-reduced-motion", css)
        _, js = self.get("/app.js")
        self.assertIn('"/api/status"', js)

    def test_status_has_no_secrets(self):
        _, data = self.get("/api/status")
        self.assertEqual(data["model"], "qwen3.5:4b")
        self.assertEqual(data["providers"], ["GEMINI_API_KEY", "NVIDIA_API_KEY"])
        self.assertEqual(data["effort"], "balanced")
        self.assertFalse(data["work_mode"])
        self.assertFalse(data["stopped"])
        self.assertNotIn("=", " ".join(data["providers"]))

    def test_effort_and_work_mode_persist(self):
        code, _ = self.post("/api/effort", {"level": "high"})
        self.assertEqual(code, 200)
        code, data = self.post("/api/work-mode", {"enabled": True})
        self.assertEqual(code, 200)
        self.assertTrue(data["work_mode"])
        _, data = self.get("/api/status")
        self.assertEqual(data["effort"], "high")
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)

    def test_model_picker_persists(self):
        code, data = self.post("/api/model", {"model": "qwen2.5:3b"})
        self.assertEqual(code, 200)
        self.assertEqual(data["model"], "qwen2.5:3b")

    def test_emergency_stop_and_resume(self):
        code, data = self.post("/api/stop", {})
        self.assertEqual(code, 200)
        self.assertTrue(data["stopped"])
        self.assertTrue(self.stop.is_file())
        code, data = self.post("/api/resume", {})
        self.assertEqual(code, 200)
        self.assertFalse(data["stopped"])
        self.assertFalse(self.stop.exists())

    def test_activity_is_real(self):
        self.activity.write_text(json.dumps({"ts": "now", "event": "done", "task": "demo"}) + "\n", encoding="utf-8")
        _, data = self.get("/api/status")
        self.assertEqual(data["activity"][0]["event"], "done")

    def test_invalid_effort_rejected(self):
        code, _ = self.post("/api/effort", {"level": "invalid"})
        self.assertEqual(code, 400)

    def test_all_visible_buttons_are_wired(self):
        html = (server.STATIC / "index.html").read_text(encoding="utf-8")
        js = (server.STATIC / "app.js").read_text(encoding="utf-8")
        for button_id in re.findall(r'<button[^>]*id="([^"]+)"', html):
            self.assertIn(button_id, js)
        for item in re.findall(r'<button class="nav-item"[^>]*>', html):
            self.assertIn("data-screen=", item)


if __name__ == "__main__":
    unittest.main()
