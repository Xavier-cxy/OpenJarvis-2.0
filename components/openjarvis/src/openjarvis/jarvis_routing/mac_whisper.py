"""Local speech recognition using the bundled Whisper tiny model."""
import os
from pathlib import Path
import subprocess

from openjarvis.speech._stubs import TranscriptionResult

PYTHON = Path("/Library/Developer/CommandLineTools/usr/bin/python3")
CACHED_MODEL = Path.home() / ".cache/whisper/tiny.pt"


def model_path() -> Path:
    override = os.environ.get("JARVIS_VOICE_MODEL")
    if override and Path(override).is_file():
        return Path(override)
    workspace = os.environ.get("JARVIS_WORKSPACE", Path.home() / "Documents" / "ChatGPT" / "Jarvis")
    candidate = Path(workspace) / "models" / "voice" / "tiny.pt"
    if candidate.is_file():
        return candidate
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "models" / "voice" / "tiny.pt"
        if candidate.is_file():
            return candidate
    return CACHED_MODEL


MODEL = model_path()
WORKER = """
import io, sys, wave
import numpy as np
import torch, whisper
torch.set_num_threads(2)
with wave.open(io.BytesIO(sys.stdin.buffer.read())) as w:
    if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, 16000):
        raise ValueError('Expected mono 16 kHz PCM')
    samples = np.frombuffer(w.readframes(w.getnframes()), dtype='<i2').astype(np.float32)/32768
result = whisper.load_model(sys.argv[1], device='cpu').transcribe(samples, fp16=False, language=sys.argv[2] or None)
print(result['text'].strip())
"""


class MacWhisper:
    backend_id = "cached-mac-whisper"

    def health(self):
        if not (PYTHON.is_file() and MODEL.is_file()):
            return False
        try:
            result = subprocess.run([str(PYTHON), "-c", "import whisper, torch"],
                                    capture_output=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return False
        return result.returncode == 0

    def transcribe(self, audio, *, format="wav", language=None):
        result = subprocess.run([str(PYTHON), "-c", WORKER, str(MODEL), language or ""],
                                input=audio, capture_output=True, timeout=120)
        if result.returncode:
            raise RuntimeError("Local Whisper could not decode this recording.")
        return TranscriptionResult(text=result.stdout.decode().strip())
