"""Tests for the ui-v2 Models screen: profiles, health, usage and routing."""
import json
import os
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.request import Request, urlopen

from ui_v2 import api, models, server, store


class FakeResponse:
    def __init__(self, seen):
        self.seen = seen

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b'{"models":[]}'

    def __iter__(self):
        return iter([b'{"message":{"content":"ok"},"done":true}\n'])


def fake_open(request, *args, **kwargs):
    body = request.data if hasattr(request, "data") else None
    seen = getattr(fake_open, "seen", None)
    if seen is not None and body:
        seen.append(json.loads(body.decode("utf-8")))
    return FakeResponse(seen)


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TemporaryDirectory())
        root = Path(self.tmp)
        env_file = root / ".env"
        config = root / "config.toml"
        config.write_text('[intelligence]\ndefault_model = "qwen3.5:4b"\n', encoding="utf-8")
        env_file.write_text("FALLBACK_ORDER=ollama,gemini,nvidia\nGEMINI_API_KEY=\nNVIDIA_API_KEY=\n", encoding="utf-8")
        self.enterContext(patch.dict(os.environ, {
            "JARVIS_UI_V2_STATE": str(root / "state.json"),
            "JARVIS_AGENT_STOP": str(root / "stop"),
            "JARVIS_UI_V2_ACTIVITY": str(root / "activity.log"),
            "JARVIS_UI_V2_ENV": str(env_file),
            "JARVIS_UI_V2_CONFIG": str(config),
            "JARVIS_UI_V2_DATA": str(root / "data"),
        }))
        self.httpd = server.create_server(port=0)
        self.port = self.httpd.server_address[1]
        thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.httpd.shutdown)
        self.addCleanup(self.httpd.server_close)

    def get(self, route):
        with urlopen(f"http://127.0.0.1:{self.port}{route}", timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def post(self, route, payload):
        request = Request(f"http://127.0.0.1:{self.port}{route}",
                          data=json.dumps(payload).encode("utf-8"),
                          headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_profiles_have_real_definitions(self):
        self.assertEqual(len(models.PROFILES), 5)
        ids = {item["id"] for item in models.PROFILES}
        self.assertEqual(ids, {"chat", "code", "study", "work", "voice"})
        for item in models.PROFILES:
            for key in ("name", "base_model", "system_prompt", "tools", "tone", "memory_scope"):
                self.assertTrue(item[key], (item["id"], key))

    def test_route_and_selection(self):
        self.assertEqual(models.route("fix this python bug"), "code")
        self.assertEqual(models.route("teach me fractions"), "study")
        self.assertEqual(models.route("plan the work deadline"), "work")
        self.assertEqual(models.route("say it aloud"), "voice")
        self.assertEqual(models.route("hello there"), "chat")
        self.assertEqual(models.set_profile("code")["profile"], "code")
        self.assertEqual(models.active_profile()["id"], "code")
        self.assertTrue(models.set_auto_router(True)["auto_router"])
        settings = store.settings()
        settings["last_message"] = "teach me fractions"
        store.save("settings", settings)
        self.assertEqual(models.active_profile()["id"], "study")

    def test_provider_health_has_no_secret_values(self):
        with patch.object(models, "ollama_models", return_value=(True, ["qwen3.5:4b"])):
            data = self.get("/api/models/providers")
        self.assertEqual(data["order"], ["ollama", "gemini", "nvidia"])
        statuses = {item["name"]: item["status"] for item in data["items"]}
        self.assertEqual(statuses["ollama"], "ready")
        self.assertIn("key configured", statuses["gemini"])
        self.assertNotIn("=", json.dumps(data))

    def test_usage_counts_saved_turns(self):
        chat = api.create_chat({"title": "Used"})
        chat["messages"] = [{"role": "assistant", "content": "hi", "provider": "gemini"}]
        store.put_chat(chat)
        data = self.get("/api/models/usage")
        self.assertEqual(data["providers"]["gemini"]["turns"], 1)
        self.assertEqual(data["providers"]["gemini"]["characters"], 2)

    def test_stream_uses_profile_when_auto_router_on(self):
        chat = api.create_chat({"title": "Voice", "model": "qwen2.5:3b"})
        self.post("/api/models/auto-router", {"enabled": True})
        seen = []
        fake_open.seen = seen
        request = Request(f"http://127.0.0.1:{self.port}/api/chat/stream",
                          data=json.dumps({"chat_id": chat["id"], "message": "say hello"}).encode("utf-8"),
                          headers={"Content-Type": "application/json"}, method="POST")
        with patch.object(api.urllib.request, "urlopen", side_effect=fake_open):
            with urlopen(request, timeout=5) as response:
                response.read()
        payload = seen[0]
        self.assertEqual(payload["model"], "qwen2.5:3b")
        self.assertEqual(payload["messages"][0]["role"], "system")
        self.assertIn("AI", payload["messages"][0]["content"])
        self.assertIn("num_predict", payload["options"])

    def test_high_effort_adds_review_instruction(self):
        self.post("/api/effort", {"level": "high"})
        chat = api.create_chat({"title": "High"})
        seen = []
        fake_open.seen = seen
        request = Request(f"http://127.0.0.1:{self.port}/api/chat/stream",
                          data=json.dumps({"chat_id": chat["id"], "message": "hello"}).encode("utf-8"),
                          headers={"Content-Type": "application/json"}, method="POST")
        with patch.object(api.urllib.request, "urlopen", side_effect=fake_open):
            with urlopen(request, timeout=5) as response:
                response.read()
        payload = seen[0]
        self.assertEqual(payload["options"]["num_predict"], 2048)
        self.assertIn("Review your answer", payload["messages"][0]["content"])

    def test_profile_endpoint(self):
        data = self.post("/api/models/profile", {"id": "work"})
        self.assertEqual(data["profile"], "work")
        data = self.get("/api/models/profiles")
        self.assertEqual(data["active"], "work")
        self.assertEqual(len(data["items"]), 5)

    def test_fine_tuning_plan_is_a_plan(self):
        text = (Path(__file__).resolve().parents[1] / "FINE-TUNING-PLAN.md").read_text(encoding="utf-8")
        self.assertIn("QLoRA", text)
        self.assertIn("not from-scratch", text)
        self.assertIn("base", text)
        self.assertIn("Kaggle", text)


if __name__ == "__main__":
    unittest.main()
