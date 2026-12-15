# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Local speech input shared by LumaDeck and the native Jarvis app."""
import io
import sys
import wave


def transcribe(audio):
    from openjarvis.jarvis_routing.mac_whisper import MacWhisper

    with wave.open(io.BytesIO(audio)) as clip:
        if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) != (1, 2, 16000):
            raise ValueError("Expected a mono 16 kHz PCM recording.")
        if not 0 < clip.getnframes() <= 16000 * 120:
            raise ValueError("Record between a moment and two minutes.")
    text = MacWhisper().transcribe(audio).text.strip()
    if not text:
        raise ValueError("No speech detected. Try a shorter, clearer recording.")
    return text


def record_turn():
    import sounddevice as sd
    from queue import Queue

    input("Press Return to record. ")
    chunks = Queue(maxsize=1200)
    def accept(data, frames, timing, status):
        if not chunks.full():
            chunks.put_nowait(bytes(data))

    with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=1600, callback=accept):
        input("Speak, then press Return to finish (up to two minutes). ")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as clip:
        clip.setparams((1, 2, 16000, 0, "NONE", ""))
        while not chunks.empty():
            clip.writeframes(chunks.get_nowait())
    return transcribe(buffer.getvalue())


if __name__ == "__main__":
    try:
        print(transcribe(sys.stdin.buffer.read(4_000_001)))
    except Exception as error:
        sys.exit(str(error))
