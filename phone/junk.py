# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Handle the phone assistant's two-step junk cleanup conversation."""
from dataclasses import dataclass
from time import monotonic
from typing import Protocol


class Mailbox(Protocol):
    def junk_ids(self, limit: int) -> list[str]:
        """List stable IDs in the provider's Junk or Spam folder."""

    def trash_if_junk(self, message_id: str) -> bool:
        """Recheck the folder and move to recoverable Trash if still junk."""


@dataclass
class Cleanup:
    ids: tuple[str, ...]
    expires: float


class JunkCommands:
    """One instance per authenticated owner and connected mailbox."""

    def __init__(self, mailbox: Mailbox):
        self.mailbox = mailbox
        self.pending: Cleanup | None = None

    def handle(self, message: str) -> str | None:
        command = " ".join(message.casefold().strip(" .!").split())
        if command in {"clean up my email junk", "clean my junk mail", "clean up my junk mail"}:
            self.pending = None
            ids = tuple(dict.fromkeys(self.mailbox.junk_ids(limit=50)))[:50]
            if not ids:
                return "Your junk folder is empty."
            self.pending = Cleanup(ids, monotonic() + 300)
            return (f"I found {len(ids)} messages in this batch from your junk folder. "
                    "Reply “move junk to trash” within five minutes to move them to Trash.")
        if command == "cancel cleanup":
            self.pending = None
            return "Cleanup canceled."
        if command != "move junk to trash":
            return None
        plan = self.pending
        self.pending = None
        if plan is None or monotonic() >= plan.expires:
            return "Ask me to clean up your email junk to start a fresh preview."
        moved = 0
        for message_id in plan.ids:
            try:
                moved += int(self.mailbox.trash_if_junk(message_id))
            except Exception:
                return (f"Cleanup stopped after {moved} confirmed moves. "
                        "Request a fresh preview to check what remains.")
        return f"Moved {moved} messages to Trash."
