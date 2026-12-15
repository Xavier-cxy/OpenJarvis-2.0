# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Conversational access to Jarvis's local capability library."""
import json

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.jarvis_routing.video_tools import GUIDES, command
from openjarvis.tools._stubs import BaseTool, ToolSpec

CONVERSATION_CONTEXT = (
    "Choose a practical next step from the current goal and corrections. For routine suggestions, "
    "give your recommendation directly. A current request takes precedence over saved style. "
    "Follow the conversation in the user's language. Use their most recent correction, "
    "and keep track of which suggestions they already tried. When a suggestion fails, "
    "reassess the evidence and offer a different next step. For actions affecting other "
    "people, consider consent and consequences. Use available tools when they help. "
    "Distinguish observations, assumptions and completed actions. Respond warmly to "
    "feelings the user expresses. Describe your capabilities and limitations accurately."
)


@ToolRegistry.register("jarvis_toolkit")
class ConversationToolkit(BaseTool):
    tool_id = "jarvis_toolkit"

    @property
    def spec(self):
        return ToolSpec(
            name=self.tool_id,
            description=("Use in ordinary conversation to check whether the local hologram board opens, "
                         "rank comparable videos by supplied view counts, analyze a public YouTube video "
                         "the user asks you to watch using Gemini, or consult a specialist guide. "
                         "Use the ordinary file_read tool for questions about source files."),
            parameters={"type": "object", "properties": {
                "action": {"type": "string", "enum": ["board_check", "outliers", "watch", "guide"]},
                "views": {"type": "object", "description": "User-supplied mapping of video titles to view counts."},
                "video_id": {"type": "string", "description": "11-character public YouTube video ID."},
                "question": {"type": "string", "description": "Question about the requested public video."},
                "guide": {"type": "string", "enum": sorted(GUIDES)},
            }, "required": ["action"]}, category="assistant", timeout_seconds=190)

    def execute(self, **params):
        action = params.get("action")
        if action == "guide" and params.get("guide") in GUIDES:
            request = "/guide " + params["guide"]
        elif action == "board_check":
            request = "/board-check"
        elif action == "outliers" and isinstance(params.get("views"), dict):
            request = "/outliers " + json.dumps(params["views"])
        elif action == "watch" and isinstance(params.get("video_id"), str):
            import re
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", params["video_id"]):
                return ToolResult(tool_name=self.tool_id, success=False, content="Invalid YouTube video ID.")
            request = f"/watch {params['video_id']} {params.get('question', '')}"
        else:
            return ToolResult(tool_name=self.tool_id, success=False, content="Missing or unsupported parameters.")
        reply, _ = command(request)
        failed = reply.startswith(("Usage:", "Configure ", "Video analysis failed", "Video analysis could not",
                                   "No video analysis", "Board check failed", "The local server did not",
                                   "Supply at least", "Guide unavailable", "The median view count is zero"))
        return ToolResult(tool_name=self.tool_id, success=not failed, content=reply)
