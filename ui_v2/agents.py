"""Multi-agent orchestration with explicit, reviewable permissions.

Agents are role-based and never receive blanket access: consequential actions
(computer control, messages, calls, shell) require a separate approval.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import api, store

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

PROMPTS = {
    "scout": "You are a research assistant. Answer from reliable knowledge, state uncertainty, and never invent sources.",
    "builder": "You are a careful builder. Propose concrete, testable steps and code; never claim you executed them.",
    "critic": "You are a reviewer. Identify concrete errors, unsupported claims and missing checks in the answer you are given.",
    "operator": "You are a macOS operator. Describe the exact actions you would take and what approval they need; never claim you performed them.",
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


def _ask(agent_id: str, text: str, max_tokens: int = 700) -> str:
    system = (PROMPTS[agent_id] + " Allowed tools: " + ", ".join(AGENTS[agent_id]["allowed"])
              + ". Be concise and honest about what you did not do.")
    payload = {
        "model": api.model_name(),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
        "stream": False,
        "options": {"num_predict": max_tokens},
    }
    request = urllib.request.Request(
        api.OLLAMA + "/api/chat", data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return "Local model is unavailable; no answer was generated."
    return str((data.get("message") or {}).get("content") or "")[:4000]


def execute(text: str, approved: bool = False, review: bool = True) -> dict:
    """Run the routed agents against the local model, then review the result."""
    result = plan(text, approved)
    answers = []
    for step in result["steps"]:
        answers.append({"agent": step["agent"], "role": AGENTS[step["agent"]]["role"],
                        "text": _ask(step["agent"], text), "allowed": step["allowed"]})
    if review:
        combined = "\n\n".join(item["text"] for item in answers)[:6000]
        answers.append({"agent": "critic", "role": "reviewer",
                        "text": _ask("critic", "Review this draft for errors and unsupported claims:\n" + combined),
                        "allowed": True})
    result["answers"] = answers
    for item in answers:
        record({"event": "agent_answer", "agent": item["agent"],
                "allowed": item["allowed"], "length": len(item["text"])})
    return result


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
