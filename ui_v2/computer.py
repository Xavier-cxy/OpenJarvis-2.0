"""Pointer, guided steps and a non-destructive desktop cleanup flow."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from . import store

HOME = Path.home()
DESKTOP = HOME / "Desktop"
VISION = Path(os.environ.get("JARVIS_VISION_HELPER",
                             HOME / "OpenJarvis" / "src" / "openjarvis" / "jarvis_routing" / "jarvis-local-vision"))
MOUSE = Path(__file__).resolve().parent / "mouse-helper"

GUIDE_STEPS = [
    {"title": "Open System Settings", "shortcut": "Press Cmd+Space, type System Settings, press Enter",
     "expect": "Settings"},
    {"title": "Open Privacy & Security", "shortcut": "Click Privacy & Security in the sidebar",
     "expect": "Privacy"},
    {"title": "Allow Accessibility", "shortcut": "Click Accessibility, then turn on the app you are using",
     "expect": "Accessibility"},
    {"title": "Allow Screen Recording", "shortcut": "Click Screen Recording, then turn on the app you are using",
     "expect": "Screen Recording"},
]


def pointer_path() -> Path:
    return store.data_path() / "pointer.json"


def manifest_path() -> Path:
    return store.data_path() / "desktop-move.json"


def archive_root() -> Path:
    return HOME / "Jarvis-Archive" / datetime.now().strftime("%Y-%m-%d")


def computer_log(name: str = "computer.log") -> list[dict]:
    path = store.data_path() / name
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows[-60:]


def record(entry: dict, name: str = "computer.log") -> dict:
    item = {"ts": int(time.time())}
    item.update(entry)
    path = store.data_path() / name
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    return item


def pointer(action: str, x: float, y: float, label: str) -> dict:
    if action not in ("point", "circle", "underline", "highlight", "bubble"):
        return {"error": "unknown pointer action"}
    record({"event": "pointer", "action": action, "x": x, "y": y, "label": label[:120]})
    return {"action": action, "x": x, "y": y, "label": label[:120]}


def do_step(action: str, x: float, y: float, approved: bool) -> dict:
    if action not in ("move", "click"):
        return {"error": "unknown action"}
    if not approved:
        record({"event": "computer_denied", "action": action, "x": x, "y": y})
        return {"done": False, "error": "Approval required."}
    if not MOUSE.is_file():
        record({"event": "computer_failed", "action": action, "error": "mouse helper missing"})
        return {"done": False, "error": "Mouse helper is not compiled."}
    try:
        result = subprocess.run([str(MOUSE), action, str(x), str(y)],
                                capture_output=True, timeout=15)
        ok = result.returncode == 0
        detail = result.stderr.decode("utf-8", errors="replace").strip()[:200]
    except (OSError, subprocess.SubprocessError) as exc:
        ok, detail = False, str(exc)[:200]
    record({"event": "computer", "action": action, "x": x, "y": y,
            "status": "done" if ok else "failed", "detail": detail})
    return {"done": ok, "error": detail if not ok else ""}


def screenshot() -> Path:
    path = store.data_path() / "screen.png"
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    subprocess.run(["/usr/sbin/screencapture", "-x", "-t", "png", str(path)],
                   capture_output=True, timeout=30, check=True)
    return path


def observe(expected: str) -> dict:
    if not VISION.is_file():
        return {"found": False, "error": "local vision helper missing"}
    try:
        image = screenshot().read_bytes()
        result = subprocess.run([str(VISION)], input=image, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"found": False, "error": str(exc)[:200]}
    text = result.stdout.decode("utf-8", errors="replace")
    found = bool(expected.strip()) and expected.casefold() in text.casefold()
    record({"event": "guide_check", "expected": expected[:80], "found": found})
    return {"found": found, "observed": text[:300]}


def _last_used(path: Path) -> datetime | None:
    try:
        result = subprocess.run(["/usr/bin/mdls", "-name", "kMDItemLastUsedDate", "-raw", str(path)],
                                capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    value = result.stdout.decode("utf-8", errors="replace").strip()
    if not value or value == "(null)":
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def desktop_scan() -> dict:
    manifest = store.load("desktop-move", {"keep": [], "moves": []})
    keep = set(manifest.get("keep", []))
    now = datetime.now(timezone.utc)
    items = []
    for path in sorted(DESKTOP.iterdir()):
        if path.name.startswith(".") or not path.is_file():
            continue
        used = _last_used(path)
        days = (now - used).days if used else None
        stale = days is None or days >= 30
        items.append({"name": path.name, "days": days, "stale": stale,
                      "keep": path.name in keep, "size": path.stat().st_size})
    return {"items": items[:200], "archive": str(archive_root())}


def desktop_keep(name: str, keep: bool) -> dict:
    if not name or "/" in name or ".." in name:
        return {"error": "invalid name"}
    manifest = store.load("desktop-move", {"keep": [], "moves": []})
    values = set(manifest.get("keep", []))
    if keep:
        values.add(name)
    else:
        values.discard(name)
    manifest["keep"] = sorted(values)
    store.save("desktop-move", manifest)
    record({"event": "desktop_keep", "name": name, "keep": keep})
    return {"name": name, "keep": keep}


def desktop_move() -> dict:
    manifest = store.load("desktop-move", {"keep": [], "moves": []})
    keep = set(manifest.get("keep", []))
    now = datetime.now(timezone.utc)
    target = archive_root()
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    moved = []
    for path in sorted(DESKTOP.iterdir()):
        if not path.is_file() or path.name in keep or path.name.startswith("."):
            continue
        used = _last_used(path)
        if used is not None and (now - used).days < 30:
            continue
        destination = target / path.name
        if destination.exists():
            continue
        shutil.move(str(path), str(destination))
        manifest.setdefault("moves", []).append({
            "name": path.name, "src": str(path), "dst": str(destination), "ts": int(time.time())})
        moved.append(path.name)
    manifest["archive"] = str(target)
    store.save("desktop-move", manifest)
    record({"event": "desktop_move", "moved": moved, "archive": str(target)})
    return {"moved": moved, "archive": str(target)}


def desktop_undo() -> dict:
    manifest = store.load("desktop-move", {"keep": [], "moves": []})
    restored = []
    remaining = []
    now = time.time()
    for entry in manifest.get("moves", []):
        destination = Path(entry.get("dst", ""))
        source = Path(entry.get("src", ""))
        if now - float(entry.get("ts", 0)) > 30 * 86400:
            remaining.append(entry)
            continue
        if destination.is_file() and source.parent.is_dir() and not source.exists():
            shutil.move(str(destination), str(source))
            restored.append(source.name)
        else:
            remaining.append(entry)
    manifest["moves"] = remaining
    store.save("desktop-move", manifest)
    record({"event": "desktop_undo", "restored": restored})
    return {"restored": restored, "remaining": len(remaining)}
