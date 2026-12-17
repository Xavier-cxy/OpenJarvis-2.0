"""Multi-agent orchestration with explicit, reviewable permissions.

Agents are role-based and never receive blanket access: consequential actions
(computer control, messages, calls, shell) require a separate approval.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from . import store

AGENTS = {
    "scout": {"role": "research", "allowed": ["web", "file_read", "board"],
              "risk": "low", "summary": "Finds information and summarises it."},
    "builder": {"role": "builder", "allowed": ["code", "make3d", "board", "file_read"],
                "risk": "medium", "summary": "Drafts code and 3D models for review."},
    "critic": {"role": "reviewer", "allowed": ["review", "file_read"],
               "risk": "low", "summary": "Checks a draft for errors and unsupported claims."},
    "operator": {"role": "operator", "allowed": ["computer", "comms", "shell_exec"],
                 "risk": "high", "summary": "Acts on the Mac and communicates; always gated."},
}

CONSEQUENTIAL = {"computer", "comms", "shell_exec", "file_write"}
ROUTES = {
    "scout": r"research|find|search|look up|explain| summarize|summarise|what is",
    "builder": r"build|make|create|code|write|draw|3d|model",
    "critic": r"check|review|verify|audit|critique",
    "operator": r"click|type|open|send|text|call|message|run|install",
}


def catalog() -> list[dict]:
    return [{"id": key, **value} for key, value in AGENTS.items()]


def route(text: str) -> list[str]:
    lowered = " " + str(text or "").casefold() + " "
    selected = [name for name, pattern in ROUTES.items() if re.search(pattern, lowered)]
    return selected or ["scout", "critic"]


def authorize(agent_id: str, action: str, approved: bool) -> tuple[bool, str]:
    agent = AGENTS.get(agent_id)
    if agent is None:
        return False, "Unknown agent."
    if action not in agent["allowed"]:
        return False, "Action is outside this agent's permissions."
    if action in CONSEQUENTIAL and not approved:
        return False, "Approval required for this action."
    return True, "allowed"


def plan(text: str, approved: bool = False) -> dict:
    steps = []
    for agent_id in route(text):
        actions = AGENTS[agent_id]["allowed"]
        action = next((a for a in actions if a in CONSEQUENTIAL), actions[0])
        allowed, reason = authorize(agent_id, action, approved)
        steps.append({"agent": agent_id, "action": action, "allowed": allowed, "reason": reason})
    return {"request": str(text or "")[:400], "steps": steps,
            "blocked": [s for s in steps if not s["allowed"]]}


def log_path() -> Path:
    return store.data_path() / "agents.log"


def record(entry: dict) -> dict:
    item = {"ts": int(time.time())}
    item.update(entry)
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    return item


def run(text: str, approved: bool = False) -> dict:
    result = plan(text, approved)
    for step in result["steps"]:
        record({"event": "agent_step", **step})
    return result
