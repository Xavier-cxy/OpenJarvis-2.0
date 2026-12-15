# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Text and library commands for the native window. Audio stays in vocal.py."""
import json
import sys
from contextlib import closing


def main():
    from openjarvis.jarvis_routing import personal, social
    command = sys.argv[1]
    if command == "library":
        with closing(personal.connect()) as db, db:
            social.prepare(db)
            project = personal.setting(db, "project", "default")
            exported = json.loads(social.command(db, "/export", "", project, "native"))
            allowed = {category for kind, category in social.CATEGORIES.items() if social.enabled(db, kind)}
            for record in exported["records"]:
                if record["category"] in allowed:
                    print(f'{record["category"]}   ·   {record["text"]}')
        return
    from openjarvis.core.types import Message, Role
    from openjarvis.engine.fallback import FallbackEngine
    history = json.load(sys.stdin)[-16:]
    question = history[-1]["text"]
    if command == "screen":
        from clicky import ask_about_screen
        try:
            print(ask_about_screen(question, region=True))
        except Exception:
            sys.exit("Screen request canceled or unavailable. Check Screen Recording permission and Gemini access.")
        return
    if question.lower().startswith("/mac "):
        from openjarvis.jarvis_routing.lumadeck import handle
        print(handle(question))
        return
    reply = personal.handle(question, "native")
    if reply is None:
        messages = [Message(role=Role.SYSTEM, content="You are Jarvis. Answer conversationally in the user's language. " + personal.guidance(question))]
        for item in history:
            messages.append(Message(role=Role.USER if item["user"] else Role.ASSISTANT, content=item["text"]))
        reply = FallbackEngine().generate(messages, model="")["content"]
    if not reply or not reply.strip():
        raise RuntimeError("Empty answer")
    print(reply)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Jarvis could not complete this request. Check your configured providers and try again.")
