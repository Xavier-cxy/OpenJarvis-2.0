#!/bin/bash
# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
OPENJARVIS="$HOME/OpenJarvis"
BAREHANDS="$HOME/barehands"
VENV="$OPENJARVIS/.venv/bin/python"
CHECK=0
[ "${1:-}" = "--check" ] && CHECK=1

die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
ok() { printf '  OK   %s\n' "$*"; }
warn() { printf '  WARN %s\n' "$*"; }
need() { command -v "$1" >/dev/null || die "Missing command: $1"; }

need python3
need uv
need ollama
need say
for dir in "$OPENJARVIS" "$BAREHANDS" "$ROOT"; do
  [ -d "$dir" ] || die "Missing directory: $dir"
done

if [ -x "$VENV" ]; then
  ok "OpenJarvis venv: $VENV"
else
  if [ "$CHECK" -eq 1 ]; then
    warn "venv missing (run: cd ~/OpenJarvis && uv sync)"
  else
    (cd "$OPENJARVIS" && uv sync)
    ok "venv created"
  fi
fi

MODEL=$( { ollama list 2>/dev/null || true; } | python3 -c "import sys; print(any(line.startswith('qwen3.5:4b') for line in sys.stdin))")
if [ "$MODEL" = "True" ]; then
  ok "Ollama model qwen3.5:4b"
elif [ "$CHECK" -eq 1 ]; then
  warn "Ollama model qwen3.5:4b missing"
else
  ollama pull qwen3.5:4b
fi

python3 - "$CHECK" <<'PY'
import json
import os
import sys
from pathlib import Path

check = sys.argv[1] == "1"
home = Path.home()
env_path = home / "OpenJarvis" / ".env"
lines = env_path.read_text(encoding="utf-8").splitlines()
wanted = "FALLBACK_ORDER=ollama,gemini,nvidia"
count = sum(line.startswith("FALLBACK_ORDER=") for line in lines)
if count == 1 and wanted in lines:
    print("  OK   FALLBACK_ORDER = ollama,gemini,nvidia")
elif check:
    print("  WARN FALLBACK_ORDER needs repair")
else:
    out, done = [], False
    for line in lines:
        if line.startswith("FALLBACK_ORDER="):
            if not done:
                out.append(wanted)
                done = True
            continue
        out.append(line)
    if not done:
        out.append(wanted)
    mode = env_path.stat().st_mode
    env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.chmod(env_path, mode)
    print("  OK   FALLBACK_ORDER repaired")

config = home / "myproject" / "config.json"
if config.is_file():
    data = json.loads(config.read_text(encoding="utf-8"))
    port = data.get("port", 8794)
    if port == 8794:
        if check:
            print("  WARN myproject still uses port 8794")
        else:
            data["port"] = 8795
            config.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            print("  OK   myproject moved to port 8795")
    else:
        print(f"  OK   myproject port {port}")
PY

if [ -x "$VENV" ]; then
  if [ "$CHECK" -eq 1 ]; then
    (cd "$ROOT" && PYTHONDONTWRITEBYTECODE=1 "$VENV" -m unittest \
      tests.test_agent_task tests.test_voice_fallback tests.test_memory_cli -q)
    ok "Demo v1 test suite"
  else
    (cd "$ROOT" && PYTHONDONTWRITEBYTECODE=1 "$VENV" -m unittest discover -s tests -q)
    ok "Full test suite"
  fi
fi

if [ "$CHECK" -eq 1 ]; then
  printf 'Check complete. Run: bash install-demo.sh\n'
else
  printf 'Demo v1 ready. Run: bash demo-v1.sh\n'
fi
