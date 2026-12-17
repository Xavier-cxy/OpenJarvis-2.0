"""Tests for approval-gated text/call, verified contacts and logging."""
import json
import os
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request, urlopen

from ui_v2 import comms, server


class CommsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(TemporaryDirectory())
        root = Path(self.tmp)
        env_file = root / ".env"
        config = root / "config.toml"
        config.write_text('[intelligence]\ndefault_model = "qwen3.5:4b"\n', encoding="utf-8")
        env_file.write_text("GEMINI_API_KEY=\n", encoding="utf-8")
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

    def post(self, route, payload):
        request = Request(f"http://127.0.0.1:{self.port}{route}",
                          data=json.dumps(payload).encode("utf-8"),
                          headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def get(self, route):
        with urlopen(f"http://127.0.0.1:{self.port}{route}", timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_contact_rules(self):
        self.assertIn("error", comms.add_contact("abc", "bad", False))
        self.assertEqual(comms.add_contact("+15550001", "My phone", True)["verified"], False)
        self.assertIn("error", comms.add_contact("+15550001", "dup", False))
        self.assertIn("error", comms.standing("+15550001", True))
        comms.verify("+15550001")
        self.assertTrue(comms.standing("+15550001", True)["standing"])
        comms.add_contact("+15550002", "Other", False)
        self.assertIn("error", comms.standing("+15550002", True))

    def test_authorization_gate(self):
        comms.add_contact("+15550001", "My phone", True)
        self.assertFalse(comms.authorize("+15550001", True, "message")[0])
        comms.verify("+15550001")
        self.assertTrue(comms.authorize("+15550001", True, "message")[0])
        self.assertFalse(comms.authorize("+15550001", False, "message")[0])
        comms.standing("+15550001", True)
        self.assertTrue(comms.authorize("+15550001", False, "message")[0])
        self.assertFalse(comms.authorize("+15559999", True, "message")[0])

    def test_inbox_reads_with_approval(self):
        comms.add_contact("+15550001", "My phone", True)
        comms.verify("+15550001")
        self.assertIn("error", comms.inbox("+15550001", approved=False))
        with patch.object(comms.subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stderr=b"", stdout=b"Mom | Are you coming?\n")):
            result = comms.inbox("+15550001", approved=True)
        self.assertEqual(result["items"], [{"sender": "Mom", "text": "Are you coming?"}])
        with patch.object(comms.subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stderr=b"", stdout=b"Mom | Yes\n")):
            code = self.post("/api/comms/inbox", {"number": "+15550001", "approved": True})
        self.assertIn("items", code)

    def test_message_prefix_and_logging(self):
        comms.add_contact("+15550001", "My phone", True)
        comms.verify("+15550001")
        comms.add_contact("+15550002", "Other", False)
        comms.verify("+15550002")
        with patch.object(comms.subprocess, "run",
                          return_value=SimpleNamespace(returncode=0, stderr=b"")) as run:
            result = comms.message("+15550002", "Hello", True)
            args = run.call_args.args[0]
        self.assertTrue(result["sent"])
        self.assertIn("/usr/bin/osascript", args)
        self.assertIn("This is Jarvis, an AI assistant. Hello", args)
        with patch.object(comms.subprocess, "run",
                          return_value=SimpleNamespace(returncode=0, stderr=b"")) as run:
            comms.message("+15550001", "Reminder", True)
            own_args = run.call_args.args[0]
        self.assertNotIn("AI assistant", own_args)
        with patch.object(comms.subprocess, "run") as run:
            denied = comms.message("+15550002", "Hello", False)
        self.assertFalse(denied["sent"])
        run.assert_not_called()
        events = [entry["event"] for entry in comms.log_items()]
        self.assertIn("message", events)
        self.assertIn("message_denied", events)

    def test_call_uses_facetime_url_and_approval(self):
        comms.add_contact("+15550001", "My phone", True)
        comms.verify("+15550001")
        with patch.object(comms.subprocess, "run",
                          return_value=SimpleNamespace(returncode=0, stderr=b"")) as run:
            result = comms.call("+15550001", True)
            args = run.call_args.args[0]
        self.assertTrue(result["started"])
        self.assertEqual(args, ["/usr/bin/open", "facetime:+15550001"])
        with patch.object(comms.subprocess, "run") as run:
            self.assertFalse(comms.call("+15550001", False)["started"])
            run.assert_not_called()

    def test_endpoints_and_options(self):
        self.assertEqual(self.post("/api/comms/contact/add",
                                   {"number": "+15550001", "label": "Me", "own": True})["number"], "+15550001")
        self.assertTrue(self.post("/api/comms/contact/verify", {"number": "+15550001"})["verified"])
        data = self.get("/api/comms/contacts")
        self.assertEqual(len(data["items"]), 1)
        options = self.get("/api/comms/options")["items"]
        names = [item["name"] for item in options]
        self.assertIn("Messages (iMessage)", names)
        self.assertIn("Twilio trial", names)
        self.assertFalse(next(item for item in options if item["name"] == "Twilio trial")["implemented"])
        with patch.object(comms.subprocess, "run",
                          return_value=SimpleNamespace(returncode=0, stderr=b"")):
            sent = self.post("/api/comms/send", {"number": "+15550001", "text": "Hi", "approved": True})
        self.assertTrue(sent["sent"])
        self.assertGreaterEqual(len(self.get("/api/comms/log")["items"]), 1)


if __name__ == "__main__":
    unittest.main()
