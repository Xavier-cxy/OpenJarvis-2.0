"""Real local endpoints for the ui-v2 screens."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from . import models, store, voice

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent
HOME = Path.home()
OLLAMA = os.environ.get("JARVIS_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
PYTHON = Path(os.environ.get("JARVIS_UI_V2_PYTHON", HOME / "OpenJarvis" / ".venv" / "bin" / "python"))


def model_name() -> str:
    return store.settings().get("model") or "qwen3.5:4b"


def chat_summary(item: dict) -> dict:
    return {
        "id": item.get("id", ""),
        "title": item.get("title", "Chat"),
        "model": item.get("model", model_name()),
        "project": item.get("project", ""),
        "updated": item.get("updated", ""),
        "messages": len(item.get("messages", [])),
    }


def get_chats() -> list[dict]:
    return [chat_summary(item) for item in store.chats()]


def get_chat(chat_id: str) -> dict | None:
    return store.chat(chat_id)


def create_chat(data: dict) -> dict:
    item = {
        "id": store.new_id(),
        "title": str(data.get("title") or "New chat")[:120],
        "model": str(data.get("model") or model_name())[:120],
        "project": str(data.get("project") or "")[:120],
        "updated": str(data.get("updated") or ""),
        "messages": [],
    }
    store.put_chat(item)
    return item


def set_chat_model(chat_id: str, model: str) -> dict | None:
    item = store.chat(chat_id)
    if item is None:
        return None
    item["model"] = model[:120]
    store.put_chat(item)
    return item


def delete_chat(chat_id: str) -> bool:
    items = [item for item in store.chats() if item.get("id") != chat_id]
    store.save("chats", items)
    return True


def regenerate(chat_id: str) -> dict | None:
    item = store.chat(chat_id)
    if item is None:
        return None
    messages = item.get("messages", [])
    if messages and messages[-1].get("role") == "assistant":
        messages.pop()
    store.put_chat(item)
    return item


def stream_chat(data: dict, emit: Callable[[dict], None]) -> None:
    chat_id = str(data.get("chat_id") or "")
    message = str(data.get("message") or "").strip()[:8000]
    if not chat_id or not message:
        emit({"error": "chat_id and message are required"})
        return
    record = store.chat(chat_id)
    if record is None:
        emit({"error": "unknown chat"})
        return
    record.setdefault("messages", []).append({"role": "user", "content": message})
    store.put_chat(record)
    settings = store.settings()
    settings["last_message"] = message
    store.save("settings", settings)
    profile = models.active_profile()
    effort = settings.get("effort", "balanced")
    limits = {"fast": 256, "balanced": 1024, "high": 2048}
    tone = settings.get("tone", "casual") if settings.get("tone_override") else profile["tone"]
    system_text = profile["system_prompt"] + " " + voice.tone_prompt(tone)
    if effort == "high":
        system_text += " Review your answer for errors before replying."
    system_message = {"role": "system", "content": system_text}
    payload = {
        "model": profile["base_model"] if settings.get("auto_router") else (record.get("model") or model_name()),
        "messages": [system_message] + [{"role": m.get("role", "user"), "content": str(m.get("content", ""))}
                     for m in record.get("messages", [])[-20:]],
        "stream": True,
        "options": {"num_predict": limits.get(effort, 1024)},
    }
    pieces: list[str] = []
    try:
        request = urllib.request.Request(
            OLLAMA + "/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            for line in response:
                if Path(os.environ.get("JARVIS_AGENT_STOP", HOME / ".openjarvis" / "agent-stop")).exists():
                    emit({"stopped": True})
                    break
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                text = str((item.get("message") or {}).get("content") or "")
                if text:
                    pieces.append(text)
                    emit({"content": text})
                if item.get("done"):
                    break
    except (urllib.error.URLError, OSError, ValueError) as exc:
        emit({"error": str(exc)[:200]})
    record = store.chat(chat_id)
    if record is not None:
        record.setdefault("messages", []).append({"role": "assistant", "content": "".join(pieces), "provider": "ollama", "profile": profile["id"]})
        record["updated"] = str(data.get("updated") or "")
        store.put_chat(record)
    emit({"done": True})


def transcribe(data: dict) -> dict:
    encoded = str(data.get("audio") or "")
    try:
        audio = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error):
        return {"error": "invalid audio"}
    if not audio or len(audio) > 8_000_000:
        return {"error": "audio too large"}
    folder = store.data_path() / "audio"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    clip = folder / "turn.wav"
    clip.write_bytes(audio)
    try:
        result = subprocess.run(
            [str(PYTHON), str(WORKSPACE / "modes" / "vocal.py")],
            input=audio, capture_output=True, timeout=120, cwd=str(WORKSPACE),
        )
    except (OSError, subprocess.SubprocessError):
        return {"error": "local speech recognition unavailable"}
    text = result.stdout.decode("utf-8", errors="replace").strip()
    if result.returncode or not text:
        return {"error": result.stderr.decode("utf-8", errors="replace").strip()[:200] or "no speech detected"}
    return {"text": text}


def add_attachment(data: dict) -> dict:
    encoded = str(data.get("content") or "")
    name = Path(str(data.get("name") or "file")).name[:120]
    try:
        body = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error):
        return {"error": "invalid attachment"}
    if len(body) > 8_000_000:
        return {"error": "attachment too large"}
    folder = store.data_path() / "attachments"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / (store.new_id() + "-" + name)
    path.write_bytes(body)
    return {"name": name, "path": str(path)}


def create_task(data: dict) -> dict:
    item = {
        "id": store.new_id(),
        "title": str(data.get("title") or "Task")[:160],
        "status": "open",
        "detail": str(data.get("detail") or "")[:4000],
        "activity": [],
    }
    store.put_task(item)
    return item


def task_action(task_id: str, action: str) -> dict | None:
    items = store.tasks()
    item = next((x for x in items if x.get("id") == task_id), None)
    if item is None:
        return None
    if action == "approve":
        item["status"] = "approved"
    elif action == "deny":
        item["status"] = "denied"
    elif action == "retry":
        item["status"] = "open"
    item.setdefault("activity", []).append({"event": action, "status": item["status"]})
    store.put_task(item)
    return item


def project_files(name: str) -> list[dict]:
    folder = store.data_path() / "projects" / name
    if not folder.is_dir():
        return []
    return [{"name": p.name, "size": p.stat().st_size}
            for p in sorted(folder.iterdir()) if p.is_file()][:200]


def continue_project(name: str) -> dict | None:
    return next((item for item in store.chats() if item.get("project") == name), None)


def search(query: str, kind: str = "all") -> list[dict]:
    query = query.strip().casefold()
    if not query:
        return []
    results: list[dict] = []
    if kind in ("all", "chats"):
        for item in store.chats():
            text = (item.get("title", "") + " " + " ".join(
                str(m.get("content", "")) for m in item.get("messages", []))).casefold()
            if query in text:
                results.append({"type": "chat", "id": item.get("id"), "title": item.get("title", "")})
    if kind in ("all", "projects"):
        for item in store.projects():
            if query in str(item.get("name", "")).casefold():
                results.append({"type": "project", "id": item.get("name"), "title": item.get("name", "")})
    if kind in ("all", "artifacts"):
        for item in store.artifacts():
            if query in str(item.get("name", "")).casefold():
                results.append({"type": "artifact", "id": item.get("id"), "title": item.get("name", "")})
    if kind in ("all", "memories"):
        for item in store.load("tasks", []):
            if query in str(item.get("title", "")).casefold():
                results.append({"type": "memory", "id": item.get("id"), "title": item.get("title", "")})
    return results[:50]


def explore_items() -> list[dict]:
    path = store.data_path() / "explore.json"
    if path.is_file():
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(value, list):
                return value[:50]
        except ValueError:
            pass
    return [
        {"name": "Explain a concept", "prompt": "Explain this clearly, then give one example.", "kind": "prompt"},
        {"name": "Review my code", "prompt": "Review this code for correctness and tests.", "kind": "skill"},
        {"name": "Plan my day", "prompt": "Turn my tasks into a realistic schedule.", "kind": "template"},
    ]


def start_explore(data: dict) -> dict:
    prompt = str(data.get("prompt") or "")[:4000]
    return create_chat({"title": str(data.get("name") or "Explore")[:120], "model": data.get("model", "")})


def create_artifact(data: dict) -> dict:
    item = {
        "id": store.new_id(),
        "name": str(data.get("name") or "Artifact")[:160],
        "type": str(data.get("type") or "document")[:40],
        "versions": [{"content": str(data.get("content") or "")[:20000], "ts": str(data.get("ts") or "")}],
    }
    store.put_artifact(item)
    return item


def add_artifact_version(artifact_id: str, data: dict) -> dict | None:
    items = store.artifacts()
    item = next((x for x in items if x.get("id") == artifact_id), None)
    if item is None:
        return None
    item.setdefault("versions", []).append({"content": str(data.get("content") or "")[:20000],
                                            "ts": str(data.get("ts") or "")})
    store.put_artifact(item)
    return item


def default_plugins() -> list[dict]:
    return [
        {"name": "text_skills", "enabled": True, "description": "Five allowlisted text operations",
         "permissions": ["local text processing", "temporary sandbox"]},
        {"name": "local_vision", "enabled": True, "description": "macOS Vision image recognition helper",
         "permissions": ["selected image"]},
        {"name": "slack", "enabled": False, "description": "Owner-only Slack DM",
         "permissions": ["Slack bot token", "read DMs", "send replies"]},
    ]


def get_plugins() -> list[dict]:
    items = store.plugins()
    return items or default_plugins()


def toggle_plugin(name: str, enabled: bool) -> list[dict]:
    items = get_plugins()
    for item in items:
        if item.get("name") == name:
            item["enabled"] = bool(enabled)
    store.put_plugins(items)
    return items


def add_plugin_folder(path: str) -> dict:
    folder = Path(path).expanduser()
    manifest = folder / "plugin.json"
    if not manifest.is_file():
        manifest = folder / "manifest.json"
    if not manifest.is_file():
        return {"error": "no plugin.json or manifest.json found"}
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except ValueError:
        return {"error": "invalid plugin manifest"}
    name = str(data.get("name") or folder.name)[:80]
    items = get_plugins()
    items = [item for item in items if item.get("name") != name]
    items.append({
        "name": name,
        "enabled": False,
        "description": str(data.get("description", ""))[:200],
        "permissions": [str(p) for p in data.get("permissions", [])][:20],
        "path": str(folder),
    })
    store.put_plugins(items)
    return {"name": name}


def keychain_items() -> list[str]:
    return [str(name) for name in store.settings().get("keys", [])]


def keychain_save(data: dict) -> dict:
    name = str(data.get("name") or "").strip()
    value = str(data.get("value") or "")
    if not name or not value or len(name) > 80 or len(value) > 400:
        return {"error": "invalid key"}
    result = subprocess.run(
        ["/usr/bin/security", "add-generic-password", "-a", "Jarvis", "-s", "jarvis-" + name,
         "-w", value, "-U"],
        capture_output=True, timeout=30,
    )
    if result.returncode:
        return {"error": "Keychain write failed"}
    state = store.settings()
    keys = list(state.get("keys", []))
    if name not in keys:
        keys.append(name)
    state["keys"] = keys
    store.save("settings", state)
    return {"names": keys}


def export_all() -> dict:
    return {name: store.load(name, [] if name != "settings" else {})
            for name in ("chats", "tasks", "projects", "artifacts", "plugins", "settings")}


def delete_all() -> dict:
    for name in ("chats", "tasks", "projects", "artifacts", "plugins", "settings"):
        path = store.collection(name)
        path.unlink(missing_ok=True)
    return {"deleted": True}
