"""Model profiles, provider health and local usage for the ui-v2 Models screen."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from . import store

HOME = Path.home()
OLLAMA = os.environ.get("JARVIS_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")

PROFILES = [
    {
        "id": "chat", "name": "Jarvis Chat", "base_model": "qwen3.5:4b",
        "system_prompt": "You are Jarvis, an AI assistant. Be clear and concise. If asked, say you are an AI, not a person.",
        "tools": ["web_search", "board", "jarvis_toolkit"], "tone": "casual", "memory_scope": "project",
    },
    {
        "id": "code", "name": "Jarvis Code", "base_model": "qwen2.5-coder:7b",
        "system_prompt": "You are Jarvis Code, an AI software assistant. Read before editing, run tests, and never claim success without evidence.",
        "tools": ["file_read", "file_write", "code_interpreter"], "tone": "concise", "memory_scope": "project",
    },
    {
        "id": "study", "name": "Jarvis Study", "base_model": "qwen3.5:4b",
        "system_prompt": "You are Jarvis Study, an AI tutor. Explain at the requested level, generate exercises, track demonstrated understanding without assuming mastery.",
        "tools": ["jarvis_toolkit"], "tone": "teacher", "memory_scope": "project",
    },
    {
        "id": "work", "name": "Jarvis Work", "base_model": "qwen3.5:4b",
        "system_prompt": "You are Jarvis Work, an AI work assistant. Plan before acting, request approval for consequential steps, and report activity.",
        "tools": ["web_search", "file_read", "jarvis_toolkit", "board"], "tone": "work", "memory_scope": "project",
    },
    {
        "id": "voice", "name": "Jarvis Voice", "base_model": "qwen2.5:3b",
        "system_prompt": "You are Jarvis Voice, an AI speaking assistant. Use short spoken sentences. Never read markdown, URLs or code aloud. Say you are an AI if asked.",
        "tools": ["board", "make3d"], "tone": "concise", "memory_scope": "session",
    },
]


def active_profile() -> dict:
    settings = store.settings()
    profile_id = settings.get("profile", "chat")
    if settings.get("auto_router"):
        profile_id = route(settings.get("last_message", ""))
    return next((p for p in PROFILES if p["id"] == profile_id), PROFILES[0])


def set_profile(profile_id: str) -> dict:
    if profile_id not in {p["id"] for p in PROFILES}:
        return {"error": "unknown profile"}
    settings = store.settings()
    settings["profile"] = profile_id
    store.save("settings", settings)
    return {"profile": profile_id}


def set_auto_router(enabled: bool) -> dict:
    settings = store.settings()
    settings["auto_router"] = bool(enabled)
    store.save("settings", settings)
    return {"auto_router": bool(enabled)}


def route(text: str) -> str:
    value = text.casefold()
    if any(word in value for word in ("code", "function", "bug", "python", "refactor", "test")):
        return "code"
    if any(word in value for word in ("learn", "teach", "explain", "study", "homework", "tutor")):
        return "study"
    if any(word in value for word in ("schedule", "meeting", "deadline", "project", "task", "work")):
        return "work"
    if any(word in value for word in ("say", "speak", "voice", "read aloud", "talk")):
        return "voice"
    return "chat"


def env_path() -> Path:
    return Path(os.environ.get("JARVIS_UI_V2_ENV", HOME / "OpenJarvis" / ".env"))


def fallback_order() -> list[str]:
    path = env_path()
    if not path.is_file():
        return ["ollama", "gemini", "nvidia"]
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("FALLBACK_ORDER="):
            return [name.strip() for name in line.split("=", 1)[1].split(",") if name.strip()]
    return ["ollama", "gemini", "nvidia"]


def ollama_models() -> tuple[bool, list[str]]:
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=2) as response:
            data = json.loads(response.read().decode("utf-8"))
        return True, [str(item.get("name", "")) for item in data.get("models", [])][:40]
    except (OSError, ValueError, urllib.error.URLError):
        return False, []


def providers() -> dict:
    path = env_path()
    names = set()
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line:
                names.add(line.split("=", 1)[0].strip())
    reachable, models = ollama_models()
    items = []
    for name in fallback_order():
        if name == "ollama":
            items.append({"name": "ollama", "configured": True, "reachable": reachable,
                          "status": "ready" if reachable else "unreachable", "model": models[:4]})
        else:
            keys = {"gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
                    "nvidia": ("NIM_API_KEY", "NVIDIA_API_KEY")}.get(name, ())
            configured = any(key in names for key in keys)
            items.append({"name": name, "configured": configured, "reachable": None,
                          "status": "key configured, not live-tested" if configured else "no key", "model": []})
    return {"order": fallback_order(), "items": items}


def usage() -> dict:
    totals: dict[str, dict] = {}
    for chat in store.chats():
        for message in chat.get("messages", []):
            if message.get("role") != "assistant":
                continue
            provider = str(message.get("provider") or "ollama")
            entry = totals.setdefault(provider, {"turns": 0, "characters": 0})
            entry["turns"] += 1
            entry["characters"] += len(str(message.get("content") or ""))
    return {"providers": totals, "note": "Local counts from saved chats; no billing data is read."}
