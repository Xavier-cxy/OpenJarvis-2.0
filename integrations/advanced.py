# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Local diagnostics, daily project briefing and authorized Home Assistant controls."""
import importlib.util
import os
import re
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx


def doctor():
    from .personal import database
    from .mac_whisper import MacWhisper
    lines = ["Jarvis diagnostics (local checks)"]
    try:
        import sounddevice
        lines.append("Audio driver: loaded; microphone recording was not started.")
    except (ImportError, OSError):
        lines.append("Audio driver unavailable. Install sounddevice in the OpenJarvis environment.")
    lines.append("Local Whisper files: " + ("present." if MacWhisper().health() else "unavailable; typed chat works."))
    path = database()
    if path.is_file():
        try:
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
                lines.append("Project database integrity: " + db.execute("PRAGMA quick_check").fetchone()[0])
        except sqlite3.Error:
            lines.append("Project database could not be read. Check its permissions and free disk space.")
    else:
        lines.append("Project memory: new workspace.")
    from openjarvis.engine.fallback import FallbackEngine
    try:
        names = [name for name, _ in FallbackEngine().provider_models()]
        lines.append("Configured providers (reachability untested): " + ", ".join(names))
    except Exception as exc:
        lines.append(f"Provider configuration unavailable ({type(exc).__name__}).")
    lines.append("VR model library: " + ("present" if (Path.home()/"barehands/media/models").is_dir() else "missing"))
    lines.append("Home Assistant: " + ("configured; device reachability untested." if
                 all(os.getenv(k) for k in ("JARVIS_HA_URL","JARVIS_HA_TOKEN","JARVIS_HA_ENTITIES")) else "setup required."))
    return "\n".join(lines)


def briefing(options):
    from . import social
    from .personal import connect
    flags = set(options.split())
    if flags - {"--news","--calendar"}:
        return "Use /briefing [--news] [--calendar]."
    today = date.today()
    with closing(connect()) as db, db:
        social.prepare(db)
        project = social.get(db,"project","default")
        rows = list(db.execute("SELECT kind,body,done FROM items WHERE project=? ORDER BY id",(project,)))
        allowed = {kind for kind in social.CATEGORIES if social.enabled(db,kind)}
    lines = [f"Daily briefing · {today} · {project}"]
    if "task" in allowed:
        tasks = [(body,done) for kind,body,done in rows if kind=="task"]
        lines.append(f"Project tasks: {sum(done for _,done in tasks)}/{len(tasks)} marked complete.")
        lines.extend("Open: "+body for body in [b for b,d in tasks if not d][:5])
    if "event" in allowed:
        events = sorted(body for kind,body,_ in rows if kind=="event" and today.isoformat()<=body[:10]<=(today+timedelta(days=7)).isoformat()
                        and re.match(r"^\d{4}-\d{2}-\d{2}\b",body))
        lines.extend("Project event: "+body for body in events[:5])
    if "learning" in allowed:
        completed = {body for kind,body,_ in rows if kind=="learning"}
        for subject,q,a in social.LESSONS:
            if f"Python {subject}: correctly answered {q} → {a}" not in completed:
                lines.append(f"Practice opportunity: Python {subject} (/learn python).")
                break
    if "--calendar" in flags:
        from openjarvis.connectors.apple_calendar import AppleCalendarConnector
        try:
            calendar = AppleCalendarConnector(days_ahead=7,days_behind=0)
            events = list(calendar.sync()) if calendar.is_connected() else []
            lines.extend(["Calendar: "+str(e.title) for e in events[:5]] or ["No upcoming events returned by Calendar; access may be unavailable."])
        except (OSError,sqlite3.Error,ValueError):
            lines.append("Calendar unavailable.")
    if "--news" in flags:
        from openjarvis.connectors.news_rss import NewsRSSConnector
        news = NewsRSSConnector()
        try:
            since = datetime.now(timezone.utc).replace(tzinfo=None)-timedelta(days=1)
            items = sorted(news.sync(since=since),key=lambda d:d.timestamp.timestamp(),reverse=True) if news.is_connected() else []
            lines.extend([f"{d.metadata.get('feed_name','RSS')}: {d.title} {d.url or ''}" for d in items[:5]]
                         or ["No recent headlines returned. Check the configured RSS feeds."])
        except (ValueError,OSError,httpx.HTTPError,TypeError):
            lines.append("News unavailable. Check RSS configuration.")
    return "\n".join(lines)


def device(command):
    from openjarvis.engine.fallback import _load_dotenv
    _load_dotenv()
    base = os.getenv("JARVIS_HA_URL","").rstrip("/")
    token = os.getenv("JARVIS_HA_TOKEN","")
    entities = set(os.getenv("JARVIS_HA_ENTITIES","").split())
    words = command.split()
    if not words or words==["list"]:
        return "Authorized entities: " + (", ".join(sorted(entities)) or "none configured.")
    if len(words) != 2:
        return "Use /device status|on|off ENTITY or /device list."
    action, entity = words
    if entity not in entities or not re.fullmatch(r"(?:light|sensor|binary_sensor)\.[a-z0-9_]+",entity):
        return "This entity is outside the local allowlist."
    if action not in {"status","on","off"} or (action!="status" and not entity.startswith("light.")):
        return "Only named lights support on/off. Sensors are read-only."
    parsed = urlsplit(base)
    if not token or parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        return "Configure an HTTPS Home Assistant URL and token on the Mac."
    try:
        with httpx.Client(base_url=base,headers={"Authorization":"Bearer "+token},timeout=5,trust_env=False) as client:
            def state():
                response = client.get("/api/states/"+entity)
                response.raise_for_status()
                return response.json()["state"]
            old = state()
            if action=="status" or old==action:
                return f"{entity}: {old}."
            if old not in {"on","off"}:
                return f"No change requested. Reported state: {old}."
            response = client.post("/api/services/light/turn_"+action,json={"entity_id":entity})
            response.raise_for_status()
            actual = state()
            if actual!=action:
                return f"Requested {action}; verification returned {actual}. Check before retrying."
            return f"Verified {entity}: {actual}. Restore previous power state with /device {old} {entity}."
    except (httpx.HTTPError,KeyError,ValueError):
        return "Could not verify device state. Check Home Assistant before retrying."


def handle(text,source):
    name,_,args = text.strip().partition(" ")
    if text.casefold().strip() in {"daily briefing","give me my daily briefing"}:
        name,args="/briefing",""
    if name=="/briefing":
        return briefing(args)
    if name in {"/doctor","/device"} and source not in {"owner Slack DM"}:
        return doctor() if name=="/doctor" else device(args)
    return None
