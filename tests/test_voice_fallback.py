# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Offline checks for voice input/output and provider fallback."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openjarvis.core.types import Message, Role
from openjarvis.engine import fallback
from openjarvis.jarvis_routing import mac_whisper
from openjarvis.jarvis_routing.mac_whisper import MacWhisper

from modes import vocal


BUNDLED_MODEL = Path(__file__).resolve().parents[1] / "models" / "voice" / "tiny.pt"


class VoiceTests(unittest.TestCase):
    @unittest.skipUnless(
        shutil.which("say") and ((Path.home() / ".cache/whisper/tiny.pt").is_file()
                                 or BUNDLED_MODEL.is_file()),
        "needs macOS say and the bundled or cached tiny Whisper model",
    )
    def test_tts_to_stt_round_trip(self):
        phrase = "Hello, this is a local voice test."
        with tempfile.TemporaryDirectory() as directory:
            clip = Path(directory) / "voice.wav"
            subprocess.run(
                ["say", "-v", "Samantha", "--data-format=LEI16@16000", "-o", str(clip), phrase],
                check=True, timeout=60,
            )
            text = vocal.transcribe(clip.read_bytes())
        self.assertIn("local voice test", text.lower())

    def test_health_check_probes_the_worker(self):
        engine = MacWhisper()
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "tiny.pt"
            model.write_bytes(b"")
            python = Path(sys.executable)
            with patch.object(mac_whisper, "PYTHON", Path("/nonexistent/python")), \
                    patch.object(mac_whisper, "MODEL", model), \
                    patch.object(mac_whisper.subprocess, "run") as run:
                self.assertFalse(engine.health())
                run.assert_not_called()
            with patch.object(mac_whisper, "PYTHON", python), \
                    patch.object(mac_whisper, "MODEL", model), \
                    patch.object(mac_whisper.subprocess, "run",
                                 return_value=SimpleNamespace(returncode=0)) as run:
                self.assertTrue(engine.health())
                run.assert_called_once()
            with patch.object(mac_whisper, "PYTHON", python), \
                    patch.object(mac_whisper, "MODEL", model), \
                    patch.object(mac_whisper.subprocess, "run",
                                 return_value=SimpleNamespace(returncode=1)):
                self.assertFalse(engine.health())


class FallbackTests(unittest.TestCase):
    def providers(self):
        return [
            fallback._Provider("ollama", "http://127.0.0.1:11434/v1", None, "qwen3.5:4b", 1),
            fallback._Provider("gemini", "https://example.invalid/v1", "fake", "gemini-flash-latest", 1),
            fallback._Provider("nvidia", "https://example.invalid/v1", "fake", "nvidia-model", 1),
        ]

    def test_model_override_applies_to_local_provider(self):
        with patch.object(fallback, "_build_providers", return_value=self.providers()):
            engine = fallback.FallbackEngine()
        seen = []

        def respond(provider, messages, temperature, limit, kwargs):
            seen.append((provider.name, provider.model))
            return {"content": "ok"}

        with patch.object(engine, "_generate_one", side_effect=respond):
            engine.generate([Message(role=Role.USER, content="Hi")], model="qwen2.5:3b")
        self.assertEqual(seen, [("ollama", "qwen2.5:3b")])

    def test_cloud_model_name_is_not_forced_on_local(self):
        with patch.object(fallback, "_build_providers", return_value=self.providers()):
            engine = fallback.FallbackEngine()
        seen = []

        def respond(provider, messages, temperature, limit, kwargs):
            seen.append((provider.name, provider.model))
            return {"content": "ok"}

        with patch.object(engine, "_generate_one", side_effect=respond):
            engine.generate([Message(role=Role.USER, content="Hi")], model="gemini-flash-latest")
        self.assertEqual(seen, [("ollama", "qwen3.5:4b")])

    def test_dotenv_ignores_current_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, ".env").write_text("OPENCODE_CWD_LEAK=leaked\n", encoding="utf-8")
            previous = os.getcwd()
            try:
                os.chdir(directory)
                with patch.dict(os.environ, {}, clear=True):
                    fallback._load_dotenv()
                    self.assertNotIn("OPENCODE_CWD_LEAK", os.environ)
            finally:
                os.chdir(previous)

    def test_signature_cache_is_bounded(self):
        engine = fallback.FallbackEngine()
        for index in range(300):
            engine._remember_signature(f"id{index}", {"sig": index})
        self.assertLessEqual(len(engine._sigs), 256)

    def test_configured_provider_order(self):
        env = {
            "FALLBACK_ORDER": "ollama,gemini,nvidia",
            "GEMINI_API_KEY": "fake",
            "NIM_API_KEY": "fake",
        }
        with patch.dict(os.environ, env, clear=True), patch.object(fallback, "_load_dotenv"):
            names = [provider.name for provider in fallback._build_providers()]
        self.assertEqual(names, ["ollama", "gemini", "nvidia"])


if __name__ == "__main__":
    unittest.main()
