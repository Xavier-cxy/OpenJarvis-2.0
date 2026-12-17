#!/usr/bin/env python3
"""Small always-on-top Jarvis companion that can talk, listen and click on this Mac.

Run from the repository root:
    ~/OpenJarvis/.venv/bin/python packaging/companion_window.py

Requires macOS Accessibility permission for click, and microphone permission for listen.
No cloud service is used: speech-to-text runs through the local Whisper model.
"""
from __future__ import annotations

import io
import sys
import threading
import wave
from pathlib import Path

import sounddevice as sd
import tkinter as tk
from tkinter import messagebox

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from modes import vocal  # noqa: E402
from ui_v2 import computer, voice  # noqa: E402

RATE = 16000


def wav_bytes(samples) -> bytes:
    import numpy as np
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(pcm.tobytes())
    return buffer.getvalue()


class Companion:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Jarvis Companion")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.geometry("+80+80")
        self.root.configure(bg="#0b1017")
        frame = tk.Frame(self.root, bg="#131b26", bd=1, relief="solid")
        frame.pack(padx=2, pady=2)
        self.orb = tk.Label(frame, text="J", font=("Helvetica", 22, "bold"), fg="#04121c",
                            bg="#7dd3fc", width=3, height=2, cursor="fleur")
        self.orb.pack(pady=(6, 4))
        self.orb.bind("<ButtonPress-1>", self.drag_start)
        self.orb.bind("<B1-Motion>", self.drag_move)
        self.text = tk.Entry(frame, width=28, bg="#1a2532", fg="#e6f1f7", insertbackground="#e6f1f7")
        self.text.pack(padx=8, pady=4)
        self.status = tk.Label(frame, text="Ready", font=("Helvetica", 9), fg="#9fb3c2", bg="#131b26")
        self.status.pack(pady=(0, 4))
        buttons = tk.Frame(frame, bg="#131b26")
        buttons.pack(pady=(0, 8))
        for label, command in (("Talk", self.talk), ("Listen", self.listen),
                               ("Click", self.click), ("Quit", self.root.destroy)):
            tk.Button(buttons, text=label, command=command, bg="#1a2532", fg="#e6f1f7").pack(
                side="left", padx=3)

    def drag_start(self, event):
        self.root._dx, self.root._dy = event.x, event.y

    def drag_move(self, event):
        x = self.root.winfo_pointerx() - getattr(self.root, "_dx", 0)
        y = self.root.winfo_pointery() - getattr(self.root, "_dy", 0)
        self.root.geometry(f"+{x}+{y}")

    def say(self, message):
        self.status.config(text=message)

    def talk(self):
        content = self.text.get().strip()
        if not content:
            self.say("Type something first")
            return
        self.say("Speaking…")
        threading.Thread(target=self._talk, args=(content,), daemon=True).start()

    def _talk(self, content):
        result = voice.speak(content, voice.choose_voice(content), tone="casual")
        self.status.after(0, lambda: self.say("Spoke " + str(len(result.get("spoken", []))) + " parts"))

    def listen(self):
        self.say("Listening… (4 seconds)")
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        try:
            samples = sd.rec(RATE * 4, samplerate=RATE, channels=1, dtype="float32")
            sd.wait()
            detected = vocal.transcribe(wav_bytes(samples.flatten()))
        except Exception as exc:
            self.status.after(0, lambda: self.say(str(exc)[:60]))
            return
        self.text.after(0, lambda: (self.text.delete(0, "end"), self.text.insert(0, detected)))
        self.status.after(0, lambda: self.say("Heard: " + detected[:60]))

    def click(self):
        window = self.root.winfo_geometry().split("+")
        x, y = int(window[1]) / self.root.winfo_screenwidth(), int(window[2]) / self.root.winfo_screenheight()
        if not messagebox.askyesno("Jarvis", "Click at the companion's position?"):
            return
        result = computer.do_step("click", x, y, True)
        self.say("Clicked" if result.get("done") else result.get("error", "Click failed"))

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Companion().run()
