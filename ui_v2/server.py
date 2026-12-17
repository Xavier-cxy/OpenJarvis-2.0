"""Stdlib server for the ui-v2 interface shell."""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import agents, api, comms, companion, computer, models, store, voice

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent
STATIC = ROOT / "static"
HOME = Path.home()
EFFORTS = ("fast", "balanced", "high")


def state_path() -> Path:
    return Path(os.environ.get("JARVIS_UI_V2_STATE", HOME / ".openjarvis" / "ui-v2-state.json"))


def stop_path() -> Path:
    return Path(os.environ.get("JARVIS_AGENT_STOP", HOME / ".openjarvis" / "agent-stop"))


def activity_path() -> Path:
    return Path(os.environ.get("JARVIS_UI_V2_ACTIVITY", HOME / ".openjarvis" / "agent-activity.log"))


def env_path() -> Path:
    return Path(os.environ.get("JARVIS_UI_V2_ENV", HOME / "OpenJarvis" / ".env"))


def config_path() -> Path:
    return Path(os.environ.get("JARVIS_UI_V2_CONFIG", HOME / ".openjarvis" / "config.toml"))


def read_state() -> dict:
    try:
        value = json.loads(state_path().read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(data: dict) -> None:
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
    path.chmod(0o600)


def default_model() -> str:
    path = config_path()
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.strip().startswith("default_model"):
                return line.split("=", 1)[1].strip().strip('"').strip("'") or "unknown"
    return "unknown"


def provider_names() -> list[str]:
    path = env_path()
    names: list[str] = []
    if not path.is_file():
        return names
    prefixes = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "NIM_API_KEY", "NVIDIA_API_KEY")
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "=" not in line:
            continue
        key = line.split("=", 1)[0].strip()
        if key.startswith(prefixes) and key not in names:
            names.append(key)
    return names


def recent_activity(limit: int = 8) -> list[dict]:
    path = activity_path()
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()[-limit:]:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        rows.append({
            "ts": str(item.get("ts", "")),
            "event": str(item.get("event", "")),
            "task": str(item.get("task", "")),
            "step": str(item.get("step", "")),
        })
    return rows


def status() -> dict:
    state = read_state()
    settings = store.settings()
    return {
        "model": str(settings.get("model", state.get("model", default_model()))),
        "models": [default_model()] + ["qwen3.5:4b", "qwen2.5:3b"],
        "providers": provider_names(),
        "effort": settings.get("effort") if settings.get("effort") in EFFORTS else "balanced",
        "work_mode": bool(settings.get("work_mode", state.get("work_mode", False))),
        "stopped": stop_path().exists(),
        "mic_ready": ((WORKSPACE / "models" / "voice" / "tiny.pt").is_file()
                      or (HOME / ".cache/whisper/tiny.pt").is_file()),
        "activity": recent_activity(),
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def send_json(self, payload: dict, code: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, name: str) -> None:
        path = STATIC / name
        if not path.is_file():
            self.send_error(404)
            return
        body = path.read_bytes()
        kind = "text/html" if name.endswith(".html") else "text/css" if name.endswith(".css") else "application/javascript"
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_stream(self, data: dict) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

        def emit(item: dict) -> None:
            try:
                self.wfile.write(("data: " + json.dumps(item) + "\n\n").encode("utf-8"))
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass

        api.stream_chat(data, emit)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path
        query = parse_qs(parsed.query)
        if route in ("/", "/index.html"):
            return self.send_file("index.html")
        if route == "/styles.css":
            return self.send_file("styles.css")
        if route == "/app.js":
            return self.send_file("app.js")
        if route == "/api/status":
            return self.send_json(status())
        if route == "/api/chats":
            return self.send_json({"items": api.get_chats()})
        if route.startswith("/api/chats/"):
            return self.send_json({"item": api.get_chat(route.split("/")[3]) or {}})
        if route == "/api/tasks":
            return self.send_json({"items": store.tasks()})
        if route == "/api/projects":
            return self.send_json({"items": store.projects()})
        if route.startswith("/api/projects/") and route.endswith("/files"):
            return self.send_json({"items": api.project_files(route.split("/")[3])})
        if route.startswith("/api/projects/") and route.endswith("/continue"):
            return self.send_json({"item": api.continue_project(route.split("/")[3]) or {}})
        if route == "/api/search":
            return self.send_json({"items": api.search(query.get("q", [""])[0], query.get("type", ["all"])[0])})
        if route == "/api/explore":
            return self.send_json({"items": api.explore_items()})
        if route == "/api/artifacts":
            return self.send_json({"items": store.artifacts()})
        if route.startswith("/api/artifacts/") and route.endswith("/export"):
            item = next((x for x in store.artifacts() if x.get("id") == route.split("/")[3]), None)
            if item is None:
                return self.send_error(404)
            body = str((item.get("versions") or [{}])[-1].get("content", "")).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="' + str(item.get("name", "artifact"))[:80] + '"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            return self.wfile.write(body)
        if route == "/api/plugins":
            return self.send_json({"items": api.get_plugins()})
        if route == "/api/models/providers":
            return self.send_json(models.providers())
        if route == "/api/models/profiles":
            data = store.settings()
            return self.send_json({"items": models.PROFILES, "active": models.active_profile()["id"],
                                   "auto_router": bool(data.get("auto_router", False))})
        if route == "/api/models/usage":
            return self.send_json(models.usage())
        if route == "/api/voice/info":
            settings = store.settings()
            return self.send_json({
                "voices": voice.available_voices(), "voice": settings.get("voice", "Samantha"),
                "tone": settings.get("tone", "casual"), "tone_auto": not settings.get("tone_override", False),
                "speaking": voice._current is not None,
                "stopped": voice.voice_stop_path().exists(),
                "settings": voice.voice_settings(settings.get("tone", "casual")),
            })
        if route == "/api/agents":
            return self.send_json({"items": agents.catalog()})
        if route == "/api/companion":
            return self.send_json(companion.info())
        if route == "/api/voice/clips":
            return self.send_json({"items": voice.clips()})
        if route == "/api/voice/report":
            return self.send_json(voice.report())
        if route == "/api/comms/contacts":
            return self.send_json({"items": comms.contacts()})
        if route == "/api/comms/log":
            return self.send_json({"items": comms.log_items()})
        if route == "/api/comms/options":
            return self.send_json({"items": comms.options()})
        if route == "/api/settings":
            data = store.settings()
            data["keys"] = api.keychain_items()
            return self.send_json(data)
        if route == "/api/settings/export":
            return self.send_json(api.export_all())
        self.send_error(404)

    def body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length > 4096:
            return {}
        try:
            value = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}
        return value if isinstance(value, dict) else {}

    def do_POST(self) -> None:
        route = self.path.split("?", 1)[0]
        data = self.body()
        if route == "/api/stop":
            path = stop_path()
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            path.write_text("stop\n", encoding="utf-8")
            return self.send_json(status())
        if route == "/api/resume":
            stop_path().unlink(missing_ok=True)
            return self.send_json(status())
        if route == "/api/effort":
            level = data.get("level")
            if level not in EFFORTS:
                return self.send_json({"error": "level must be fast, balanced or high"}, 400)
            state = read_state()
            state["effort"] = level
            write_state(state)
            settings = store.settings()
            settings["effort"] = level
            store.save("settings", settings)
            return self.send_json(status())
        if route == "/api/work-mode":
            enabled = bool(data.get("enabled"))
            state = read_state()
            state["work_mode"] = enabled
            write_state(state)
            settings = store.settings()
            settings["work_mode"] = enabled
            store.save("settings", settings)
            return self.send_json(status())
        if route == "/api/model":
            model = data.get("model")
            if not isinstance(model, str) or not model or len(model) > 120:
                return self.send_json({"error": "invalid model"}, 400)
            state = read_state()
            state["model"] = model
            write_state(state)
            settings = store.settings()
            settings["model"] = model
            store.save("settings", settings)
            return self.send_json(status())
        if route == "/api/chat/stream":
            return self.send_stream(data)
        if route == "/api/chats":
            return self.send_json({"item": api.create_chat(data)})
        if route.startswith("/api/chats/") and route.endswith("/regenerate"):
            return self.send_json({"item": api.regenerate(route.split("/")[3]) or {}})
        if route.startswith("/api/chats/") and route.endswith("/model"):
            chat_id = route.split("/")[3]
            return self.send_json({"item": api.set_chat_model(chat_id, str(data.get("model") or "")) or {}})
        if route.startswith("/api/chats/") and route.endswith("/delete"):
            api.delete_chat(route.split("/")[3])
            return self.send_json({"deleted": True})
        if route == "/api/transcribe":
            return self.send_json(api.transcribe(data))
        if route == "/api/attachments":
            return self.send_json(api.add_attachment(data))
        if route == "/api/tasks":
            return self.send_json({"item": api.create_task(data)})
        if route.startswith("/api/tasks/") and route.rsplit("/", 1)[1] in ("approve", "deny", "retry"):
            parts = route.split("/")
            return self.send_json({"item": api.task_action(parts[3], parts[4]) or {}})
        if route == "/api/projects":
            name = str(data.get("name") or "").strip()[:80]
            if not name:
                return self.send_json({"error": "name required"}, 400)
            folder = store.data_path() / "projects" / name
            folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            store.put_project({"name": name, "path": str(folder), "description": str(data.get("description") or "")[:200]})
            return self.send_json({"name": name})
        if route == "/api/explore/start":
            return self.send_json({"item": api.start_explore(data)})
        if route == "/api/artifacts":
            return self.send_json({"item": api.create_artifact(data)})
        if route.startswith("/api/artifacts/") and route.endswith("/version"):
            return self.send_json({"item": api.add_artifact_version(route.split("/")[3], data) or {}})
        if route == "/api/comms/contact/add":
            return self.send_json(comms.add_contact(str(data.get("number") or ""),
                                                     str(data.get("label") or ""),
                                                     bool(data.get("own"))))
        if route == "/api/comms/contact/verify":
            return self.send_json(comms.verify(str(data.get("number") or "")))
        if route == "/api/comms/contact/standing":
            return self.send_json(comms.standing(str(data.get("number") or ""),
                                                 bool(data.get("enabled"))))
        if route == "/api/comms/send":
            return self.send_json(comms.message(str(data.get("number") or ""),
                                                str(data.get("text") or ""),
                                                bool(data.get("approved"))))
        if route == "/api/comms/inbox":
            return self.send_json(comms.inbox(str(data.get("number") or ""),
                                              int(data.get("limit") or 10), bool(data.get("approved"))))
        if route == "/api/comms/call":
            return self.send_json(comms.call(str(data.get("number") or ""),
                                             bool(data.get("approved"))))
        if route == "/api/agents/execute":
            return self.send_json(agents.execute(str(data.get("text") or ""),
                                                  bool(data.get("approved")),
                                                  bool(data.get("review", True))))
        if route in ("/api/agents/plan", "/api/agents/run"):
            text = str(data.get("text") or "")
            approved = bool(data.get("approved"))
            return self.send_json(agents.plan(text, approved) if route.endswith("plan") else agents.run(text, approved))
        if route == "/api/companion/toggle":
            return self.send_json(companion.toggle(bool(data.get("enabled"))))
        if route == "/api/companion/move":
            return self.send_json(companion.move(float(data.get("x") or 0), float(data.get("y") or 0)))
        if route == "/api/companion/click":
            return self.send_json(companion.click(float(data.get("x") or 0), float(data.get("y") or 0),
                                                  bool(data.get("approved"))))
        if route == "/api/companion/talk":
            return self.send_json(companion.talk(str(data.get("text") or ""),
                                                 str(data.get("tone") or "casual")))
        if route == "/api/voice/preview":
            text = str(data.get("text") or "")[:4000]
            settings = store.settings()
            selected = voice.choose_voice(text, str(data.get("tone") or settings.get("tone", "casual")),
                                          str(data.get("voice") or settings.get("voice", "")))
            return self.send_json(voice.speak(text, selected, tone=store.settings().get("tone", "casual")))
        if route == "/api/voice/stop":
            return self.send_json({"stopped": voice.stop()})
        if route == "/api/voice/resume":
            return self.send_json({"stopped": not voice.resume()})
        if route == "/api/voice/make-clips":
            return self.send_json(voice.make_clips())
        if route == "/api/voice/rate":
            return self.send_json(voice.rate_clip(str(data.get("name") or ""), int(data.get("score") or 0),
                                                  str(data.get("note") or "")))
        if route == "/api/models/profile":
            return self.send_json(models.set_profile(str(data.get("id") or "")))
        if route == "/api/models/auto-router":
            return self.send_json(models.set_auto_router(bool(data.get("enabled"))))
        if route == "/api/plugins/toggle":
            return self.send_json({"items": api.toggle_plugin(str(data.get("name") or ""), bool(data.get("enabled")))})
        if route == "/api/plugins/add":
            return self.send_json(api.add_plugin_folder(str(data.get("path") or "")))
        if route == "/api/settings":
            current = store.settings()
            if "voice" in data:
                current["voice"] = str(data["voice"])[:80]
            if "tone" in data:
                tone = str(data["tone"])[:80]
                if tone == "auto":
                    current["tone_override"] = False
                else:
                    current["tone"] = tone
                    current["tone_override"] = True
            for key in ("privacy", "accessibility"):
                if isinstance(data.get(key), dict):
                    current.setdefault(key, {}).update({k: bool(v) for k, v in data[key].items()})
            store.save("settings", current)
            return self.send_json(current)
        if route == "/api/keychain":
            return self.send_json(api.keychain_save(data))
        if route == "/api/settings/delete":
            if not data.get("confirm"):
                return self.send_json({"error": "confirm required"}, 400)
            return self.send_json(api.delete_all())
        self.send_error(404)


def create_server(host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def main() -> int:
    port = int(os.environ.get("JARVIS_UI_V2_PORT", "8797"))
    server = create_server(port=port)
    print(f"Jarvis UI v2: http://127.0.0.1:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
