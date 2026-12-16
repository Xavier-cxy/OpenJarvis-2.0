"""Local JSON storage for the ui-v2 screens."""
from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path
from typing import Any

LOCK = threading.Lock()


def data_path() -> Path:
    return Path(os.environ.get("JARVIS_UI_V2_DATA", Path(__file__).resolve().parent / "data"))


def collection(name: str) -> Path:
    return data_path() / f"{name}.json"


def load(name: str, default: Any) -> Any:
    path = collection(name)
    if not path.is_file():
        return default
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def save(name: str, value: Any) -> None:
    path = collection(name)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with LOCK:
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.chmod(0o600)
        os.replace(temp, path)


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def chats() -> list[dict]:
    return load("chats", [])


def chat(chat_id: str) -> dict | None:
    return next((item for item in chats() if item.get("id") == chat_id), None)


def put_chat(value: dict) -> None:
    items = [item for item in chats() if item.get("id") != value.get("id")]
    items.insert(0, value)
    items = items[:100]
    save("chats", items)


def tasks() -> list[dict]:
    return load("tasks", [])


def put_task(value: dict) -> None:
    items = [item for item in tasks() if item.get("id") != value.get("id")]
    items.insert(0, value)
    items = items[:200]
    save("tasks", items)


def projects() -> list[dict]:
    return load("projects", [])


def put_project(value: dict) -> None:
    items = [item for item in projects() if item.get("name") != value.get("name")]
    items.insert(0, value)
    save("projects", items)


def artifacts() -> list[dict]:
    return load("artifacts", [])


def put_artifact(value: dict) -> None:
    items = [item for item in artifacts() if item.get("id") != value.get("id")]
    items.insert(0, value)
    save("artifacts", items)


def plugins() -> list[dict]:
    return load("plugins", [])


def put_plugins(values: list[dict]) -> None:
    save("plugins", values)


def settings() -> dict:
    defaults = {
        "voice": "Samantha",
        "tone": "casual",
        "privacy": {"local_memory": True, "cloud_fallback": True, "analytics": False},
        "accessibility": {"reduced_motion": False, "large_text": False, "captions": False},
    }
    saved = load("settings", {})
    defaults.update(saved)
    return defaults
