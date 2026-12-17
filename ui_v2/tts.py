"""Optional text-to-speech backends for Jarvis.

macOS ``say`` is always available. A local neural voice (Piper) can be enabled
with ``JARVIS_TTS=piper`` and ``JARVIS_PIPER_MODEL=/path/to/voice.onnx``;
no cloud speech service is used.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def backends() -> dict[str, bool]:
    return {
        "say": shutil.which("say") is not None or Path("/usr/bin/say").is_file(),
        "piper": shutil.which("piper") is not None,
    }


def configured() -> str:
    choice = os.environ.get("JARVIS_TTS", "say").casefold()
    return choice if choice in ("say", "piper") else "say"


def neural_available() -> bool:
    return (configured() == "piper" and backends()["piper"]
            and bool(os.environ.get("JARVIS_PIPER_MODEL")))


def synth_file(text: str, destination: Path, voice: str | None = None, rate: int = 175) -> bool:
    """Render text to a WAV/AIFF file with the configured backend."""
    if neural_available():
        model = os.environ["JARVIS_PIPER_MODEL"]
        command = ["piper", "--model", model, "--output_file", str(destination)]
        try:
            result = subprocess.run(command, input=text.encode("utf-8"),
                                    capture_output=True, timeout=120)
        except (OSError, subprocess.SubprocessError):
            return False
        return result.returncode == 0 and destination.is_file()
    command = ["/usr/bin/say", "-v", voice or "Samantha", "-r", str(rate),
               "-o", str(destination), text]
    try:
        result = subprocess.run(command, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and destination.is_file()
