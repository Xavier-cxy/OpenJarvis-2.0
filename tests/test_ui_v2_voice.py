"""Tests for the ui-v2 voice speaker and blind listening harness."""
import json
import os
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.request import Request, urlopen

from ui_v2 import voice


class FakeProc:
    def __init__(self):
        self.terminated = False

    def poll(self):
        return 0

    def communicate(self, input=None, timeout=None):
        return b"", b""

    def wait(self, timeout=None):
        return 0

    def terminate(self):
        self.terminated = True

    def kill(self):
        pass


class NaturalVoiceTests(unittest.TestCase):
    def test_backends_and_settings(self):
        from ui_v2 import tts
        self.assertIn("say", tts.backends())
        self.assertEqual(tts.configured(), "say")
        settings = voice.voice_settings("teacher")
        self.assertEqual(settings["rate"], 165)
        self.assertIn("say", settings["backends"])

    def test_prosody_adds_only_supported_commands(self):
        result = voice.prosody("First, then next.", 175, 1)
        self.assertIn("[[slnc 110]]", result)
        self.assertIn("[[rate 172]]", result)
        self.assertNotIn("pitch", result)


class BundledModelTests(unittest.TestCase):
    def test_bundled_model_is_used(self):
        from integrations import mac_whisper
        model = mac_whisper.model_path()
        self.assertTrue(model.is_file())
        self.assertEqual(model.name, "tiny.pt")
        self.assertLess(model.stat().st_size, 100 * 1024 * 1024)

    def test_override_wins(self):
        from integrations import mac_whisper
        with TemporaryDirectory() as directory:
            fake = Path(directory) / "custom.pt"
            fake.write_bytes(b"x")
            with patch.dict(os.environ, {"JARVIS_VOICE_MODEL": str(fake)}):
                self.assertEqual(mac_whisper.model_path(), fake)


class VoiceTests(unittest.TestCase):
    def clean(self, text, lang=None):
        return voice.clean_for_speech(text, lang)

    def test_cleaning_removes_markdown_urls_code_and_emoji(self):
        text = "# Title\nUse `os.system()` and [docs](https://example.com) https://open.ai 🎉\n- first\n**bold**"
        result = self.clean(text, "en")
        self.assertNotIn("https", result)
        self.assertNotIn("os.system", result)
        self.assertIn("docs", result)
        self.assertNotIn("🎉", result)
        self.assertNotIn("#", result)
        self.assertIn("code", result)

    def test_numbers_and_dates_are_spoken(self):
        self.assertIn("eighteen", self.clean("The 18th is fine.", "en"))
        self.assertIn("dix-huit", self.clean("Le 18 juin.", "fr"))
        self.assertIn("one hundred", self.clean("I read 120 pages.", "en") or "120 pages")

    def test_language_and_voice_choice(self):
        self.assertEqual(voice.language("Bonjour, merci"), "fr")
        self.assertEqual(voice.language("Hello there"), "en")
        with patch.object(voice, "available_voices", return_value=["Samantha", "Thomas", "Amélie", "Daniel"]):
            self.assertEqual(voice.choose_voice("Bonjour", "casual"), "Amélie")
            self.assertEqual(voice.choose_voice("Hello", "professional"), "Daniel")
            self.assertEqual(voice.choose_voice("Hello", "casual", "Samantha"), "Samantha")
            self.assertIn("Samantha", voice.available_voices())

    def test_tone_prompt_keeps_ai_honesty(self):
        for tone in ("casual", "professional", "teacher", "concise", "work"):
            text = voice.tone_prompt(tone)
            self.assertIn("AI", text)
            self.assertIn("fact", text)

    def test_speak_is_sentence_by_sentence_and_interruptible(self):
        with patch.object(voice.subprocess, "Popen", return_value=FakeProc()), \
                patch.object(voice, "available_voices", return_value=["Samantha"]):
            result = voice.speak("First one. Second two.", "Samantha", cancelled=lambda: False)
        self.assertEqual(len(result["spoken"]), 2)
        self.assertFalse(result["stopped"])
        with patch.object(voice.subprocess, "Popen", return_value=FakeProc()), \
                patch.object(voice, "available_voices", return_value=["Samantha"]):
            stopped = voice.speak("First one. Second two.", "Samantha", cancelled=lambda: True)
        self.assertEqual(stopped["spoken"], [])
        self.assertTrue(stopped["stopped"])


class VoiceApiTests(unittest.TestCase):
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
            "JARVIS_VOICE_STOP": str(root / "voice-stop"),
            "JARVIS_UI_V2_ACTIVITY": str(root / "activity.log"),
            "JARVIS_UI_V2_ENV": str(env_file),
            "JARVIS_UI_V2_CONFIG": str(config),
            "JARVIS_UI_V2_DATA": str(root / "data"),
        }))
        from ui_v2 import server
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

    def test_info_and_preview(self):
        with patch.object(voice, "available_voices", return_value=["Samantha", "Thomas"]):
            info = self.get("/api/voice/info")
        self.assertEqual(info["voice"], "Samantha")
        self.assertIn("Samantha", info["voices"])
        with patch.object(voice.subprocess, "Popen", return_value=FakeProc()), \
                patch.object(voice, "available_voices", return_value=["Samantha"]):
            data = self.post("/api/voice/preview", {"text": "Hello there. Bye.", "voice": "Samantha"})
        self.assertEqual(len(data["spoken"]), 2)

    def test_stop_and_resume(self):
        self.assertTrue(self.post("/api/voice/stop", {})["stopped"])
        self.assertTrue(Path(os.environ["JARVIS_VOICE_STOP"]).is_file())
        self.assertFalse(self.post("/api/voice/resume", {})["stopped"])
        self.assertFalse(Path(os.environ["JARVIS_VOICE_STOP"]).exists())

    def test_clips_rating_and_no_unsupported_claim(self):
        folder = voice.listening_dir()
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "human_1.wav").write_bytes(b"fake")
        def fake_run(command, *args, **kwargs):
            output = Path(command[command.index("-o") + 1])
            output.write_bytes(b"fake")
            return None

        with patch.object(voice.subprocess, "run", side_effect=fake_run):
            created = self.post("/api/voice/make-clips", {})
        self.assertEqual(len(created["created"]), 5)
        self.assertTrue((folder / "jarvis_1.wav").exists())
        data = self.get("/api/voice/clips")
        self.assertEqual(len(data["items"]), 6)
        result = self.post("/api/voice/rate", {"name": "human_1.wav", "score": 4, "note": "clear"})
        self.assertEqual(result["count"], 1)
        self.assertIn("No claim of indistinguishability", result["claim"])
        bad = self.post("/api/voice/rate", {"name": "../escape", "score": 5})
        self.assertIn("error", bad)


if __name__ == "__main__":
    unittest.main()
