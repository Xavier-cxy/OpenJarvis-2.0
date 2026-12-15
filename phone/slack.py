# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Run Jarvis as an owner-only Slack DM app using Socket Mode."""
import os
from threading import Lock

from openjarvis.connectors.gmail import GmailConnector, _gmail_get, _GMAIL_API_BASE
from openjarvis.core.types import Message, Role
from openjarvis.engine.fallback import FallbackEngine, _load_dotenv
from openjarvis.jarvis_routing.personal import guidance, handle
from phone.junk import JunkCommands


class GmailJunk:
    def __init__(self):
        self.connector = GmailConnector()

    def junk_ids(self, limit):
        def fetch(token):
            response = _gmail_get(f"{_GMAIL_API_BASE}/messages", token, {
                "labelIds": "SPAM", "includeSpamTrash": "true", "maxResults": str(limit)
            })
            response.raise_for_status()
            return [item["id"] for item in response.json().get("messages", [])]
        return self.connector._call_with_refresh(fetch)

    def trash_if_junk(self, message_id):
        def labels(token):
            response = _gmail_get(f"{_GMAIL_API_BASE}/messages/{message_id}", token, {"format": "minimal"})
            if response.status_code == 404:
                return []
            response.raise_for_status()
            return response.json().get("labelIds", [])
        if "SPAM" not in self.connector._call_with_refresh(labels):
            return False
        self.connector.delete_message(message_id)
        return True


def owner_dm(event, owner):
    return (bool(owner) and event.get("user") == owner and event.get("channel_type") == "im"
            and not event.get("subtype") and not event.get("bot_id") and bool(event.get("text")))


def owner_reply(text, junk):
    reply = handle(text, "owner Slack DM")
    if reply is not None:
        return reply
    reply = junk.handle(text)
    if reply is not None:
        return reply
    prompt = ("You are Jarvis in a Slack DM. Choose a useful next step when intent is clear. "
              "Mail cleanup uses the exact command 'clean up my email junk'. "
              "Other external actions are unavailable here. " + guidance(text))
    return FallbackEngine().generate([Message(role=Role.SYSTEM, content=prompt),
                                      Message(role=Role.USER, content=text)], model="")["content"]


def main():
    _load_dotenv()
    settings = ["SLACK_BOT_TOKEN", "SLACK_APP_TOKEN", "JARVIS_SLACK_OWNER"]
    missing = [key for key in settings if not os.environ.get(key)]
    if missing:
        raise SystemExit("Configure these names in ~/OpenJarvis/.env: " + ", ".join(missing))
    from slack_bolt import App
    from slack_bolt.adapter.socket_mode import SocketModeHandler

    owner = os.environ["JARVIS_SLACK_OWNER"]
    mailbox = GmailJunk()
    junk = JunkCommands(mailbox)
    lock = Lock()
    app = App(token=os.environ["SLACK_BOT_TOKEN"])

    @app.event("message")
    def respond(event, say):
        if not owner_dm(event, owner):
            return
        text = event["text"]
        try:
            with lock:
                reply = owner_reply(text, junk)
        except Exception:
            reply = "The request failed. Check your connected Gmail account or model service on the Mac."
        say(text=reply[:3900], mrkdwn=False, unfurl_links=False, unfurl_media=False)

    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()


if __name__ == "__main__":
    main()
