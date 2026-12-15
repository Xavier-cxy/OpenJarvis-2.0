# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Local, project-scoped notes, tasks and response preferences."""
from contextlib import closing
from pathlib import Path
import os
import re
import sqlite3
import subprocess
from . import social, text_skills

HELP = """Personal workspace commands
/doctor | /briefing [--news] [--calendar] | /device list
/social — conversation settings, study, memory controls and check-ins
/project NAME | /project
/remember TEXT | /memories | /recall WORDS | /correct ID TEXT | /forget ID
/task TEXT | /tasks | /next | /done ID | /reopen ID
/lessons — show the response preferences learned from your feedback
/style brief|detailed|auto | /language english|french|auto
You can also say “remember that …”, “what do you remember about …?” or “add a task to …”."""

ALIASES = (
    (r"(?:what(?:'s| is) next|what should I do next|what should I work on next|quelle est la prochaine étape)\??", "/next"),
    (r"(?:what have you learned about my preferences|show my improvement notes)\??", "/lessons"),
    (r"(?:remember that|souviens-toi que|retiens que) (.+)", "/remember"),
    (r"(?:what do you remember about|que sais-tu sur) (.+?)\??", "/recall"),
    (r"(?:what do you remember|show my memories|montre mes souvenirs)\??", "/memories"),
    (r"(?:add a task to|ajoute une tâche pour) (.+)", "/task"),
    (r"(?:show my tasks|montre mes tâches)\??", "/tasks"),
)
STYLES = {"brief": "Keep the answer brief.", "detailed": "Explain in detail with concrete steps.", "auto": ""}
LANGUAGES = {"english": "Answer in English.", "french": "Answer in French.", "auto": ""}


def database():
    return Path(os.environ.get("JARVIS_PERSONAL_DB", Path.home() / ".openjarvis/personal/workspace.db"))


def connect():
    configured = os.environ.get("JARVIS_PERSONAL_DB")
    path = Path(configured or Path.home() / ".openjarvis/personal/workspace.db").expanduser()
    if not path.is_absolute():
        path = Path.cwd() / path
    parent = path.parent
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if parent.resolve() != Path.cwd().resolve():
        parent.chmod(0o700)
    os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
    path.chmod(0o600)
    db = sqlite3.connect(path, timeout=3)
    db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS items
                (id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, kind TEXT, body TEXT, done INTEGER DEFAULT 0,
                 UNIQUE(project, kind, body))""")
    return db


def setting(db, key, default):
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def guidance(text=""):
    if not database().is_file():
        return social.conversational_hint(text) if text else ""
    try:
        with closing(connect()) as db, db:
            social.prepare(db)
            return " ".join(filter(None, (STYLES.get(setting(db, "style", "auto")),
                                          LANGUAGES.get(setting(db, "language", "auto")),
                                          social.context(db,text) if text else "")))
    except (OSError, sqlite3.Error):
        return ""


def opening():
    if not database().is_file():
        return ""
    try:
        with closing(connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            social.prepare(db)
            return social.checkin(db)
    except (OSError, sqlite3.Error):
        return ""


def handle(text, source="chat"):

    from .advanced import handle as advanced_command
    advanced_reply = advanced_command(text,source)
    if advanced_reply is not None:
        return advanced_reply
    text = text.strip()
    recipe = re.fullmatch(r"create a text skill ([a-z][a-z0-9-]*) to (.+)",text,re.I)
    invocation = re.fullmatch(r"use my ([a-z][a-z0-9-]*) skill (?:on|with) (.+)", text, re.I | re.S)
    if invocation:
        text = "/use " + invocation[1].lower() + " " + invocation[2]
    if recipe:
        text = "/create-text " + recipe[1].lower() + " " + recipe[2]
    if text.casefold() in {"teach me python","i want to learn python","apprends-moi python"}:
        text = "/learn python"
    transform = re.fullmatch(r"(trim|uppercase|lowercase|sort lines|unique lines)((?: then (?:trim|uppercase|lowercase|sort lines|unique lines)){0,4}) (?:this text|these lines):\s*(.+)", text, re.I | re.S)
    if transform:
        operations = (transform[1]+transform[2]).lower()
        text = "/transform " + operations + ": " + transform[3]
    feedback = text.casefold().rstrip(".!").strip()
    learned_styles = {
        "your answers are too long": "brief", "i prefer shorter answers": "brief",
        "keep your answers short": "brief", "tes réponses sont trop longues": "brief",
        "i prefer more detailed answers": "detailed", "give me more detail from now on": "detailed",
        "je préfère des réponses détaillées": "detailed",
    }
    if feedback in learned_styles:
        text = "/learn-style " + learned_styles[feedback]
    for pattern, name in ALIASES:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            text = " ".join((name, *match.groups()))
            break
    name, _, arg = text.partition(" ")
    name, arg = name.lower(), arg.strip()
    if name == "/personal":
        return HELP
    if name not in {"/project", "/remember", "/memories", "/recall", "/correct", "/forget", "/task",
                    "/tasks", "/done", "/reopen", "/style", "/language", "/next", "/lessons", "/learn-style", "/social","/export","/event","/memory","/expire",
                    "/learn","/answer","/checkins","/use","/skills-local","/create-text","/transform"}:
        return None
    if len(arg) > 4000:
        return "Use at most 4,000 characters."
    try:
        with closing(connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            social.prepare(db)
            return dispatch(db, name, arg, source)
    except sqlite3.IntegrityError:
        return "That entry already exists in this project."
    except (OSError, sqlite3.Error, subprocess.SubprocessError):
        return "Jarvis could not access the local workspace database."


def dispatch(db, name, arg, source):
    project = setting(db, "project", "default")
    if name in {"/use","/skills-local","/create-text","/transform"}:
        return text_skills.command(db,name,arg)
    if name in {"/social","/export","/event","/memory","/expire","/learn","/answer","/checkins"}:
        return social.command(db,name,arg,project,source)
    kind = "task" if name in {"/task","/tasks","/next","/done","/reopen"} else "note"
    if name in {"/task","/tasks","/next","/done","/reopen","/remember","/memories","/recall"} and not social.enabled(db,kind):
        return "This project memory category is disabled."
    if name == "/next":
        row = db.execute("SELECT id, body FROM items WHERE project=? AND kind='task' AND done=0 "
                         "ORDER BY id LIMIT 1", (project,)).fetchone()
        if row:
            return f"Next in {project}: {row[1]} (#{row[0]}, your oldest open task)."
        return f"No open tasks in {project}. Add one with ‘add a task to …’."
    if name == "/lessons":
        return setting(db, "style_note", "No response-style feedback saved yet.")
    if name == "/learn-style":
        if arg not in {"brief", "detailed"}:
            return HELP
        note = f"Improvement note: use {arg} answers by default. A specific request takes priority."
        db.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)", [("style", arg), ("style_note", note)])
        social.preference_stamp(db,"style",source)
        social.preference_stamp(db,"style_note",source)
        return note
    if name in {"/style", "/language", "/project"}:
        key = name[1:]
        if not arg:
            return f"{key}: {setting(db, key, 'default' if key == 'project' else 'auto')}"
        if name != "/project":
            options = STYLES if name == "/style" else LANGUAGES
            arg = arg.casefold()
            if arg not in options:
                return "Choose " + ", ".join(options)
        elif len(arg) > 80:
            return "Project names can contain up to 80 characters."
        db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, arg))
        if key in {"style","language"}:
            social.preference_stamp(db,key,source)
        if key == "style":
            db.execute("DELETE FROM settings WHERE key='style_note'")
        return f"{key}: {arg}"
    if name in {"/remember", "/task"}:
        if not arg:
            return HELP
        kind = "note" if name == "/remember" else "task"
        cursor = db.execute("INSERT INTO items(project,kind,body) VALUES(?,?,?)", (project, kind, arg))
        social.stamp(db,cursor.lastrowid,source)
        return f"Saved {kind} #{cursor.lastrowid} in {project}."
    if name in {"/memories", "/tasks", "/recall"}:
        kind = "task" if name == "/tasks" else "note"
        if name == "/recall" and not arg:
            return "Supply words to search for."
        terms = arg.casefold().split() if name == "/recall" else []
        rows = db.execute("SELECT id,body,done FROM items WHERE project=? AND kind=? ORDER BY id",
                          (project, kind))
        lines = [f"#{i} " + ("[done] " if done else "") + body for i, body, done in rows
                 if all(term in body.casefold() for term in terms)]
        return project + "\n" + ("\n".join(lines) or "No matching entries.")
    identifier, _, replacement = arg.partition(" ")
    if not re.fullmatch(r"#?[0-9]{1,18}", identifier) or bool(replacement.strip()) != (name == "/correct"):
        return HELP
    i = int(identifier.lstrip("#"))
    if name == "/forget":
        cursor = db.execute("DELETE FROM items WHERE project=? AND id=?", (project, i))
    elif name == "/correct":
        cursor = db.execute("UPDATE items SET body=? WHERE project=? AND id=? AND kind IN ('note','event','task')",
                            (replacement.strip(), project, i))
    else:
        cursor = db.execute("UPDATE items SET done=? WHERE project=? AND id=? AND kind='task'",
                            (name == "/done", project, i))
    if not cursor.rowcount:
        return f"No matching entry #{i} in {project}."
    if name != "/forget":
        social.stamp(db,i,source)
    return f"{ {'/correct':'Updated','/forget':'Forgot','/done':'Completed','/reopen':'Reopened'}[name]} #{i}."
