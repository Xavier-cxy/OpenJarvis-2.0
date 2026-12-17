"""Endpoint tests for the ui-v2 Phase 2 screens."""
import base64
import json
import os
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ui_v2 import api, server, store


class FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        return iter([
            b'{"message":{"content":"Hello"},"done":false}\n',
            b'{"message":{"content":" world"},"done":true}\n',
        ])


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TemporaryDirectory())
        root = Path(self.tmp)
        env_file = root / ".env"
        config = root / "config.toml"
        config.write_text('[intelligence]\ndefault_model = "qwen3.5:4b"\n', encoding="utf-8")
        env_file.write_text("GEMINI_API_KEY=\n", encoding="utf-8")
        values = {
            "JARVIS_UI_V2_STATE": str(root / "state.json"),
            "JARVIS_AGENT_STOP": str(root / "stop"),
            "JARVIS_UI_V2_ACTIVITY": str(root / "activity.log"),
            "JARVIS_UI_V2_ENV": str(env_file),
            "JARVIS_UI_V2_CONFIG": str(config),
            "JARVIS_UI_V2_DATA": str(root / "data"),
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
            status, body = response.status, response.read().decode("utf-8")
        return status, json.loads(body) if route.startswith("/api/") and response.headers.get_content_type() == "application/json" else body

    def post(self, route, payload):
        request = Request(
            f"http://127.0.0.1:{self.port}{route}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, response.read().decode("utf-8")
        except HTTPError as error:
            return error.code, error.read().decode("utf-8")

    def json_post(self, route, payload):
        code, body = self.post(route, payload)
        return code, json.loads(body) if code < 400 else body

    def test_chat_lifecycle_and_regenerate(self):
        code, data = self.json_post("/api/chats", {"title": "Test", "model": "qwen2.5:3b"})
        self.assertEqual(code, 200)
        chat_id = data["item"]["id"]
        code, data = self.json_post("/api/chats/" + chat_id + "/model", {"model": "qwen3.5:4b"})
        self.assertEqual(data["item"]["model"], "qwen3.5:4b")
        with patch.object(api.urllib.request, "urlopen", return_value=FakeResponse()):
            code, body = self.post("/api/chat/stream", {"chat_id": chat_id, "message": "Hi"})
            self.assertEqual(code, 200)
            self.assertIn("Hello", body)
            self.assertIn("world", body)
        _, data = self.get("/api/chats/" + chat_id)
        roles = [m["role"] for m in data["item"]["messages"]]
        self.assertEqual(roles, ["user", "assistant"])
        self.json_post("/api/chats/" + chat_id + "/regenerate", {})
        _, data = self.get("/api/chats/" + chat_id)
        self.assertEqual([m["role"] for m in data["item"]["messages"]], ["user"])
        self.json_post("/api/chats/" + chat_id + "/delete", {})
        _, data = self.get("/api/chats")
        self.assertEqual(data["items"], [])

    def test_tasks_approve_deny_retry(self):
        _, data = self.json_post("/api/tasks", {"title": "Ship"})
        task_id = data["item"]["id"]
        for action, expected in (("approve", "approved"), ("deny", "denied"), ("retry", "open")):
            code, data = self.json_post("/api/tasks/" + task_id + "/" + action, {})
            self.assertEqual(data["item"]["status"], expected)
        _, data = self.get("/api/tasks")
        self.assertEqual(len(data["items"][0]["activity"]), 3)

    def test_projects_files_and_continue(self):
        self.json_post("/api/projects", {"name": "Garden", "description": "plants"})
        chat = self.json_post("/api/chats", {"title": "Garden chat", "project": "Garden"})[1]["item"]
        folder = store.data_path() / "projects" / "Garden"
        (folder / "notes.md").write_text("hello", encoding="utf-8")
        _, data = self.get("/api/projects")
        self.assertEqual(data["items"][0]["name"], "Garden")
        _, data = self.get("/api/projects/Garden/files")
        self.assertEqual(data["items"][0]["name"], "notes.md")
        _, data = self.get("/api/projects/Garden/continue")
        self.assertEqual(data["item"]["id"], chat["id"])

    def test_search_explore_and_attachments(self):
        self.json_post("/api/chats", {"title": "Garden plan"})
        _, data = self.get("/api/search?q=garden&type=chats")
        self.assertEqual(data["items"][0]["type"], "chat")
        _, data = self.get("/api/explore")
        self.assertGreaterEqual(len(data["items"]), 3)
        _, data = self.json_post("/api/explore/start", {"name": "Explain", "prompt": "hi"})
        self.assertTrue(data["item"]["id"])
        content = base64.b64encode(b"file body").decode()
        _, data = self.json_post("/api/attachments", {"name": "note.txt", "content": content})
        self.assertEqual(data["name"], "note.txt")
        self.assertTrue((store.data_path() / "attachments" / (data["path"].split("/")[-1])).is_file())

    def test_artifacts_versions_and_export(self):
        item = self.json_post("/api/artifacts", {"name": "Doc", "type": "document", "content": "v1"})[1]["item"]
        _, data = self.json_post("/api/artifacts/" + item["id"] + "/version", {"content": "v2"})
        self.assertEqual(len(data["item"]["versions"]), 2)
        code, body = self.get("/api/artifacts/" + item["id"] + "/export")
        self.assertEqual(code, 200)
        self.assertEqual(body, "v2")

    def test_plugins_toggle_and_add(self):
        _, data = self.get("/api/plugins")
        self.assertTrue(data["items"])
        name = data["items"][0]["name"]
        _, data = self.json_post("/api/plugins/toggle", {"name": name, "enabled": False})
        self.assertFalse(next(x for x in data["items"] if x["name"] == name)["enabled"])
        folder = store.data_path() / "candidate"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "plugin.json").write_text(json.dumps({"name": "Demo", "permissions": ["files"]}), encoding="utf-8")
        _, data = self.json_post("/api/plugins/add", {"path": str(folder)})
        self.assertEqual(data["name"], "Demo")

    def test_settings_keychain_export_delete(self):
        code, data = self.json_post("/api/settings", {"voice": "Thomas", "tone": "teacher",
                                                      "privacy": {"analytics": True}})
        self.assertEqual(data["voice"], "Thomas")
        self.assertTrue(data["privacy"]["analytics"])
        with patch.object(api.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
            code, data = self.json_post("/api/keychain", {"name": "GEMINI_API_KEY", "value": "fake"})
        self.assertEqual(data["names"], ["GEMINI_API_KEY"])
        self.assertNotIn("fake", json.dumps(data))
        _, data = self.get("/api/settings/export")
        self.assertIn("chats", data)
        code, _ = self.json_post("/api/settings/delete", {"confirm": False})
        self.assertEqual(code, 400)
        code, data = self.json_post("/api/settings/delete", {"confirm": True})
        self.assertTrue(data["deleted"])

    def test_transcribe_uses_local_worker(self):
        audio = base64.b64encode(b"RIFFfake").decode()
        with patch.object(api.subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stdout=b"hello", stderr=b"")):
            _, data = self.json_post("/api/transcribe", {"audio": audio})
        self.assertEqual(data["text"], "hello")

    def test_agents_execute_uses_local_model(self):
        from ui_v2 import agents

        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self):
                return json.dumps({"message": {"content": "A careful draft."}}).encode("utf-8")

        with patch.object(agents.urllib.request, "urlopen", return_value=Response()):
            result = agents.execute("explain this", review=False)
        self.assertEqual(result["answers"][0]["text"], "A careful draft.")

    def test_agents_route_and_permissions(self):
        from ui_v2 import agents
        self.assertIn("builder", agents.route("build me a 3d castle"))
        self.assertIn("operator", agents.route("send a text"))
        self.assertFalse(agents.authorize("scout", "shell_exec", True)[0])
        self.assertFalse(agents.authorize("operator", "comms", False)[0])
        self.assertTrue(agents.authorize("operator", "comms", True)[0])
        code, data = self.get("/api/agents")
        self.assertEqual(code, 200)
        self.assertEqual(len(data["items"]), 4)
        code, data = self.json_post("/api/agents/run", {"text": "click the button"})
        self.assertEqual(code, 200)
        self.assertTrue(data["blocked"])

    def test_companion_toggle_move_and_talk(self):
        code, data = self.get("/api/companion")
        self.assertEqual(code, 200)
        self.assertFalse(data["state"]["enabled"])
        code, data = self.json_post("/api/companion/toggle", {"enabled": True})
        self.assertEqual(code, 200)
        self.assertTrue(data["enabled"])
        code, data = self.json_post("/api/companion/move", {"x": 0.5, "y": 0.4})
        self.assertEqual(code, 200)
        self.assertEqual(data["x"], 0.5)
        with patch("ui_v2.voice.speak", return_value={"spoken": ["hello"]}):
            code, data = self.json_post("/api/companion/talk", {"text": "hello"})
        self.assertEqual(code, 200)
        self.assertEqual(data["mode"], "speaking")

    def test_companion_click_requires_approval(self):
        code, data = self.json_post("/api/companion/click", {"x": 0.2, "y": 0.3, "approved": False})
        self.assertEqual(code, 200)
        self.assertFalse(data["click"]["done"])

    def test_js_is_balanced_and_wires_buttons(self):
        html = (server.STATIC / "index.html").read_text(encoding="utf-8")
        js = (server.STATIC / "app.js").read_text(encoding="utf-8")
        self.assertEqual(js.count("{"), js.count("}"))
        import re
        for button_id in re.findall(r'<button[^>]*id="([^"]+)"', html):
            self.assertIn(button_id, js)


if __name__ == "__main__":
    unittest.main()
