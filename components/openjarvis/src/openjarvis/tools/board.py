"""Board tool - lets Jarvis put cards, images and 3D models on the barehands board."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

_ACTIONS = (
    "present", "add_card", "add_img", "hand", "explode", "assemble", "clear", "reset", "ring",
)
_RING_STATES = ("idle", "listening", "thinking", "speaking")


@ToolRegistry.register("board")
class BoardTool(BaseTool):
    """Show things on the hologram board instead of describing them in text."""

    tool_id = "board"

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="board",
            description=(
                "Control the on-screen hologram board. Use it whenever the user asks to SEE "
                "something. Actions: 'present' (put a titled text panel center stage; needs "
                "title and body), 'add_card' (add a small note card; needs title and body), "
                "'add_img' (show an image; src like 'misc/logo.png'), 'hand' (deliver a 3D "
                "model; src like 'models/car.glb' or 'holo/car.glb'), 'explode' / 'assemble' "
                "(pull the current 3D model apart or back together), 'clear' (remove "
                "everything), 'reset' (ring back to center), 'ring' (set the ring state: "
                "idle, listening, thinking or speaking)."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": list(_ACTIONS)},
                    "title": {"type": "string", "description": "Panel or card title."},
                    "body": {"type": "string", "description": "Panel or card text."},
                    "src": {
                        "type": "string",
                        "description": "File inside the board's media folder, e.g. models/car.glb.",
                    },
                    "state": {"type": "string", "enum": list(_RING_STATES)},
                },
                "required": ["action"],
            },
            category="board",
            timeout_seconds=10.0,
        )

    @staticmethod
    def _url() -> str:
        return os.environ.get("BAREHANDS_URL", "http://127.0.0.1:8794").rstrip("/")

    def _post(self, cmd: dict) -> int:
        req = urllib.request.Request(
            self._url() + "/cmd",
            data=json.dumps(cmd).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status
        except urllib.error.HTTPError as exc:
            return exc.code

    def execute(self, **params: Any) -> ToolResult:
        action = str(params.get("action", "")).strip()
        if action not in _ACTIONS:
            return ToolResult(tool_name="board", success=False,
                              content=f"Unknown action {action!r}. Use one of: {', '.join(_ACTIONS)}.")
        if action == "ring":
            state = str(params.get("state", "")).strip()
            if state not in _RING_STATES:
                return ToolResult(tool_name="board", success=False,
                                  content=f"state must be one of: {', '.join(_RING_STATES)}.")
            folder = Path(os.environ.get("BAREHANDS_DIR", "~/barehands")).expanduser() / "state"
            try:
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "state").write_text(state)
            except OSError as exc:
                return ToolResult(tool_name="board", success=False, content=f"Cannot set ring: {exc}")
            return ToolResult(tool_name="board", success=True, content=f"Ring set to {state}.")

        cmd: dict[str, Any] = {"a": action}
        for key in ("title", "body", "src"):
            if params.get(key):
                cmd[key] = str(params[key])
        if action in ("add_card", "present") and not (cmd.get("title") or cmd.get("body")):
            return ToolResult(tool_name="board", success=False, content=f"{action} needs a title and body.")
        if action in ("add_img", "hand") and not cmd.get("src"):
            return ToolResult(tool_name="board", success=False, content=f"{action} needs src.")
        try:
            status = self._post(cmd)
        except (urllib.error.URLError, OSError):
            return ToolResult(
                tool_name="board", success=False,
                content="The board is not running. Start it with: cd ~/barehands && python3 server.py",
            )
        if status == 204:
            return ToolResult(tool_name="board", success=True, content=f"Board accepted '{action}'.")
        return ToolResult(tool_name="board", success=False,
                          content=f"Board rejected '{action}' (HTTP {status}). Check the file name in media/.")


__all__ = ["BoardTool"]
