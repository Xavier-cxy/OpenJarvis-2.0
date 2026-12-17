"""A small on-screen Jarvis companion: point, click, talk and listen."""
from __future__ import annotations

from . import computer, store, voice


def state() -> dict:
    return store.load("companion", {
        "enabled": False, "mode": "idle", "x": 0.86, "y": 0.14, "label": "",
    })


def update(**changes) -> dict:
    current = state()
    current.update(changes)
    store.save("companion", current)
    return current


def toggle(enabled: bool) -> dict:
    return update(enabled=bool(enabled), mode="idle" if not enabled else state().get("mode", "idle"))


def move(x: float, y: float) -> dict:
    return update(x=round(float(x), 4), y=round(float(y), 4))


def click(x: float, y: float, approved: bool) -> dict:
    result = computer.do_step("click", float(x), float(y), bool(approved))
    return update(mode="clicking" if result.get("done") else "idle",
                  label=(result.get("error") or "clicked")[:80], **{"click": result})


def talk(text: str, tone: str = "casual") -> dict:
    content = str(text or "").strip()[:1000]
    if not content:
        return {"spoken": []}
    result = voice.speak(content, voice.choose_voice(content, tone), tone=tone)
    return update(mode="speaking" if result.get("spoken") else "idle",
                  label=content[:80], **{"speak": result})


def info() -> dict:
    return {"state": state(), "mouse_ready": computer.MOUSE.is_file()}
