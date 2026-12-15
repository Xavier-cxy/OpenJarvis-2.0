#!/bin/bash
# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
set -euo pipefail

cd "$(dirname "$0")"
PY="$HOME/OpenJarvis/.venv/bin/python"
export BAREHANDS_DIR="$HOME/barehands"
TMP="$(mktemp -d)"
SERVER_PID=""
[ -x "$PY" ] || { printf 'ERROR: run bash install-demo.sh first\n' >&2; exit 1; }

cleanup() {
  if [ -n "$SERVER_PID" ]; then kill "$SERVER_PID" 2>/dev/null || true; fi
  rm -f "$BAREHANDS_DIR/media/holo/agent-demo.glb"
  rm -rf "$TMP"
}
trap cleanup EXIT

if ! python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8794/stage.html', timeout=1)" >/dev/null 2>&1; then
  (cd "$HOME/barehands" && exec python3 server.py >"$TMP/server.log" 2>&1) &
  SERVER_PID=$!
  for _ in $(seq 1 30); do
    if python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8794/stage.html', timeout=1)" >/dev/null 2>&1; then break; fi
    sleep 0.2
  done
  if ! python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8794/stage.html', timeout=1)" >/dev/null 2>&1; then
    printf 'ERROR: hologram board did not start; server log follows:\n' >&2
    cat "$TMP/server.log" >&2
    exit 1
  fi
fi

printf '\n[1/4] voice in and out\n'
say -v Samantha --data-format=LEI16@16000 -o "$TMP/voice.wav" "Hello, this is a local voice test."
printf '  out: speech synthesized to a 16 kHz WAV\n'
printf '  in:  %s\n' "$("$PY" modes/vocal.py < "$TMP/voice.wav")"

printf '\n[2/4] automatic fallback (local Qwen only, no cloud calls)\n'
FALLBACK_ORDER=ollama "$PY" - <<'PY'
from openjarvis.core.types import Message, Role
from openjarvis.engine.fallback import FallbackEngine
engine = FallbackEngine()
result = engine.generate(
    [Message(role=Role.USER, content="Answer with exactly the word OK.")],
    model="qwen3.5:4b", temperature=0, max_tokens=256,
)
print("  provider:", result.get("provider"))
print("  answer:", repr((result.get("content") or "").strip()))
PY

printf '\n[3/4] persistent preferences (isolated demo database)\n'
export JARVIS_PERSONAL_DB="$TMP/workspace.db"
"$PY" memory.py style brief
"$PY" memory.py language french
"$PY" memory.py style
"$PY" memory.py language

printf '\n[4/4] supervised agent task\n'
"$PY" agent_task.py resume
printf 'yes\n' | "$PY" agent_task.py run
"$PY" agent_task.py stop
printf 'yes\n' | "$PY" agent_task.py run
"$PY" agent_task.py resume

printf '\nDemo v1 complete.\n'
