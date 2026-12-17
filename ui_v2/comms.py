"""Approval-gated text and call with verified contacts and a full activity log."""
from __future__ import annotations

import json
import re
import subprocess
import time
from pathlib import Path

from . import store

IMESSAGE_SCRIPT = """on run argv
  set recipient to item 1 of argv
  set bodyText to item 2 of argv
  tell application "Messages"
    set targetService to 1st service whose service type = iMessage
    set targetBuddy to buddy recipient of targetService
    send bodyText to targetBuddy
  end tell
end run"""


def contacts() -> list[dict]:
    return store.load("comms_contacts", [])


def save_contacts(items: list[dict]) -> None:
    store.save("comms_contacts", items)


def log_path() -> Path:
    return store.data_path() / "comms.log"


def log(entry: dict) -> dict:
    record = {"ts": int(time.time())}
    record.update(entry)
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def log_items(limit: int = 30) -> list[dict]:
    path = log_path()
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def find(number: str) -> dict | None:
    return next((item for item in contacts() if item.get("number") == number), None)


def add_contact(number: str, label: str, own: bool) -> dict:
    number = str(number).strip()
    if not re.fullmatch(r"\+?\d{7,15}", number):
        return {"error": "Use digits only, optionally starting with +."}
    if find(number):
        return {"error": "Number already added."}
    items = contacts()
    items.append({"number": number, "label": str(label or number)[:80],
                  "own": bool(own), "verified": False, "standing": False})
    save_contacts(items)
    return {"number": number, "verified": False}


def verify(number: str) -> dict:
    items = contacts()
    item = next((x for x in items if x.get("number") == number), None)
    if item is None:
        return {"error": "Unknown number."}
    item["verified"] = True
    save_contacts(items)
    log({"event": "contact_verified", "number": number, "status": "ok"})
    return {"number": number, "verified": True}


def standing(number: str, enabled: bool) -> dict:
    items = contacts()
    item = next((x for x in items if x.get("number") == number), None)
    if item is None:
        return {"error": "Unknown number."}
    if not item.get("own") or not item.get("verified"):
        return {"error": "Standing rules are only allowed for your own verified number."}
    item["standing"] = bool(enabled)
    save_contacts(items)
    log({"event": "standing_rule", "number": number, "status": str(bool(enabled))})
    return {"number": number, "standing": item["standing"]}


def authorize(number: str, approved: bool, action: str) -> tuple[bool, str]:
    item = find(number)
    if item is None:
        return False, "Number is not in your contacts."
    if not item.get("verified"):
        return False, "Number is not verified by you."
    if approved:
        return True, "approved now"
    if item.get("standing") and item.get("own"):
        return True, "standing rule for your own number"
    return False, "Approval required."


def message(number: str, text: str, approved: bool) -> dict:
    body = str(text or "").strip()[:2000]
    allowed, reason = authorize(number, approved, "message")
    if not allowed:
        log({"event": "message_denied", "channel": "imessage", "number": number,
             "status": "denied", "reason": reason, "preview": body[:120]})
        return {"sent": False, "error": reason}
    item = find(number)
    outgoing = body if item.get("own") else "This is Jarvis, an AI assistant. " + body
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-e", IMESSAGE_SCRIPT, "--", number, outgoing],
            capture_output=True, timeout=60,
        )
        ok = result.returncode == 0
        detail = result.stderr.decode("utf-8", errors="replace").strip()[:200]
    except (OSError, subprocess.SubprocessError) as exc:
        ok, detail = False, str(exc)[:200]
    log({"event": "message", "channel": "imessage", "number": number,
         "status": "sent" if ok else "failed", "approval": reason,
         "preview": outgoing[:160], "detail": detail})
    return {"sent": ok, "error": detail if not ok else ""}


def call(number: str, approved: bool) -> dict:
    allowed, reason = authorize(number, approved, "call")
    if not allowed:
        log({"event": "call_denied", "channel": "facetime", "number": number,
             "status": "denied", "reason": reason})
        return {"started": False, "error": reason}
    try:
        result = subprocess.run(["/usr/bin/open", "facetime:" + number],
                                capture_output=True, timeout=30)
        ok = result.returncode == 0
        detail = result.stderr.decode("utf-8", errors="replace").strip()[:200]
    except (OSError, subprocess.SubprocessError) as exc:
        ok, detail = False, str(exc)[:200]
    log({"event": "call", "channel": "facetime", "number": number,
         "status": "started" if ok else "failed", "approval": reason, "detail": detail})
    return {"started": ok, "error": detail if not ok else ""}


INBOX_SCRIPT = """on run argv
  set recipient to item 1 of argv
  set maxCount to (item 2 of argv) as integer
  tell application "Messages"
    set targetService to 1st service whose service type = iMessage
    set targetBuddy to buddy recipient of targetService
    set recent to messages of targetBuddy
    set total to count of recent
    if total > maxCount then
      set startIndex to total - maxCount + 1
    else
      set startIndex to 1
    end if
    set output to ""
    repeat with i from startIndex to total
      set m to item i of recent
      set output to output & ((sender of m) as text) & " | " & ((text of m) as text) & linefeed
    end repeat
    return output
  end tell
end run"""


def inbox(number: str, limit: int = 10, approved: bool = False) -> dict:
    allowed, reason = authorize(number, approved, "read")
    if not allowed:
        log({"event": "inbox_denied", "channel": "imessage", "number": number, "status": "denied", "reason": reason})
        return {"items": [], "error": reason}
    count = max(1, min(25, int(limit or 10)))
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-e", INBOX_SCRIPT, "--", number, str(count)],
            capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"items": [], "error": str(exc)[:200]}
    if result.returncode:
        return {"items": [], "error": result.stderr.decode("utf-8", errors="replace").strip()[:200]}
    items = []
    for line in result.stdout.decode("utf-8", errors="replace").splitlines():
        sender, sep, text = line.partition(" | ")
        if sep:
            items.append({"sender": sender.strip()[:80], "text": text.strip()[:2000]})
    log({"event": "inbox", "channel": "imessage", "number": number,
         "status": "read", "count": len(items)})
    return {"items": items}


def options() -> list[dict]:
    return [
        {"name": "Messages (iMessage)", "cost": "$0 for iMessage; SMS may use your carrier plan",
         "limits": "Recipient must be a Messages buddy; requires Automation permission",
         "credentials": "Signed in to Messages; no API key", "implemented": True},
        {"name": "FaceTime audio", "cost": "$0", "limits": "Initiates via facetime: URL; you confirm in FaceTime",
         "credentials": "Signed in to FaceTime", "implemented": True},
        {"name": "Twilio trial", "cost": "Free 30-day trial: 100 SMS, 75 voice minutes",
         "limits": "Verified recipients only, max 5; custom message bodies not allowed; 50 SMS/day",
         "credentials": "Twilio account and verified numbers", "implemented": False},
        {"name": "Telegram bot", "cost": "Free (bot API)", "limits": "Recipient must start the bot first",
         "credentials": "Bot token from BotFather and chat ID", "implemented": False},
        {"name": "Slack bot", "cost": "Free tier", "limits": "Owner-only DM; this is chat, not phone/SMS",
         "credentials": "SLACK_BOT_TOKEN, SLACK_APP_TOKEN, JARVIS_SLACK_OWNER", "implemented": False},
    ]
